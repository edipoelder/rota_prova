import sys
import csv
import time
import requests
import math
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from collections import defaultdict
import os

# ========== CONSTANTES ==========
DISTANCIA_CIDADES = 250      # km – limite para incluir uma aresta na visão geral
DISTANCIA_VIAGEM = 500       # km – limite máximo de distância total da rota proposta
CACHE_FILE = "cache_distancia.csv"

# ========== FUNÇÕES AUXILIARES ==========
def calcular_distancia_haversine(lat1, lon1, lat2, lon2):
    """Distância geodésica (linha reta) em km."""
    R = 6371
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

def consultar_coordenadas(cidade, estado):
    """Consulta coordenadas via Nominatim."""
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": f"{cidade}, {estado}, Brasil",
        "format": "json",
        "limit": 1,
        "accept-language": "pt"
    }
    headers = {"User-Agent": "ConsultaGPX/1.0 (contato@exemplo.com)"}
    try:
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        dados = response.json()
        if dados:
            return float(dados[0]["lat"]), float(dados[0]["lon"])
        else:
            print(f"❌ Cidade não encontrada: {cidade} - {estado}")
            return None
    except Exception as e:
        print(f"⚠️ Erro ao consultar {cidade}: {str(e)}")
        return None

def consultar_rota_osrm(lat1, lon1, lat2, lon2):
    """
    Consulta rota rodoviária via OSRM.
    Retorna (distancia_km, tempo_min) ou None em caso de erro.
    """
    url = "http://router.project-osrm.org/route/v1/driving/"
    coord1 = f"{lon1},{lat1}"
    coord2 = f"{lon2},{lat2}"
    query = f"{coord1};{coord2}"
    params = {"overview": "false", "steps": "false", "geometries": "geojson"}
    try:
        resp = requests.get(url + query, params=params)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") == "Ok" and data.get("routes"):
            route = data["routes"][0]
            distancia_m = route["distance"]   # metros
            tempo_s = route["duration"]       # segundos
            return distancia_m / 1000.0, tempo_s / 60.0
        else:
            print(f"⚠️ OSRM retornou erro para {coord1} -> {coord2}")
            return None
    except Exception as e:
        print(f"⚠️ Erro na consulta OSRM: {str(e)}")
        return None

# ========== GERENCIAMENTO DE CACHE ==========
def carregar_cache():
    """Carrega o cache de distâncias do arquivo CSV."""
    cache = {}
    if not os.path.exists(CACHE_FILE):
        return cache
    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Chave normalizada (ordem alfabética dos nomes)
            c1 = row["cidade1"].strip()
            e1 = row["estado1"].strip()
            c2 = row["cidade2"].strip()
            e2 = row["estado2"].strip()
            if (c1, e1) > (c2, e2):
                c1, e1, c2, e2 = c2, e2, c1, e1
            key = (c1, e1, c2, e2)
            cache[key] = (float(row["distancia_km"]), float(row["tempo_min"]))
    return cache

def salvar_cache(cache):
    """Salva o cache em arquivo CSV (sobrescreve)."""
    with open(CACHE_FILE, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["cidade1", "estado1", "cidade2", "estado2", "distancia_km", "tempo_min"])
        for (c1, e1, c2, e2), (dist, tempo) in cache.items():
            writer.writerow([c1, e1, c2, e2, f"{dist:.2f}", f"{tempo:.1f}"])

def obter_distancia_tempo(cidade1, estado1, lat1, lon1, cidade2, estado2, lat2, lon2, cache):
    """
    Retorna (distancia_km, tempo_min) para o par.
    Primeiro verifica no cache; se não existir, consulta OSRM e atualiza o cache.
    """
    # Normalizar chave
    c1, e1, c2, e2 = cidade1, estado1, cidade2, estado2
    if (c1, e1) > (c2, e2):
        c1, e1, c2, e2 = c2, e2, c1, e1
    key = (c1, e1, c2, e2)
    if key in cache:
        return cache[key]
    # Consultar OSRM
    resultado = consultar_rota_osrm(lat1, lon1, lat2, lon2)
    if resultado is None:
        # Fallback: distância haversine e tempo estimado (velocidade média 60 km/h)
        dist = calcular_distancia_haversine(lat1, lon1, lat2, lon2)
        tempo = dist / 60.0 * 60  # 60 km/h -> minutos
        print(f"   ⚠️ Usando fallback (haversine) para {cidade1}-{cidade2}")
    else:
        dist, tempo = resultado
    # Salvar no cache (em memória e depois em disco)
    cache[key] = (dist, tempo)
    return dist, tempo

# ========== CRIAÇÃO DE ARQUIVOS ==========
def criar_gpx_waypoints(cidades, nome_arquivo, descricao="Pontos"):
    """Cria GPX apenas com waypoints."""
    gpx = Element("gpx")
    gpx.set("version", "1.1")
    gpx.set("creator", "Script Python - OSRM")
    gpx.set("xmlns", "http://www.topografix.com/GPX/1/1")
    gpx.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
    gpx.set("xsi:schemaLocation", "http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd")
    metadata = SubElement(gpx, "metadata")
    nome = SubElement(metadata, "name")
    nome.text = descricao
    for idx, cid in enumerate(cidades, 1):
        lat, lon = cid["coordenadas"]
        wpt = SubElement(gpx, "wpt")
        wpt.set("lat", str(lat))
        wpt.set("lon", str(lon))
        SubElement(wpt, "name").text = f"{cid['nome']} - {cid['estado']}"
        SubElement(wpt, "desc").text = f"Cidade: {cid['nome']}, Estado: {cid['estado']}"
        SubElement(wpt, "type").text = "Cidade"
        SubElement(wpt, "cmt").text = f"Ponto {idx}"
    xml_str = tostring(gpx, encoding="unicode")
    dom = minidom.parseString(xml_str.encode('utf-8'))
    with open(nome_arquivo, "w", encoding="utf-8") as f:
        f.write(dom.toprettyxml(indent="  "))
    print(f"✅ GPX salvo: {nome_arquivo}")

def criar_gpx_com_rota(cidades_ordenadas, nome_arquivo):
    """Cria GPX com waypoints e um track ligando as cidades na ordem."""
    gpx = Element("gpx")
    gpx.set("version", "1.1")
    gpx.set("creator", "Script Python - OSRM")
    gpx.set("xmlns", "http://www.topografix.com/GPX/1/1")
    gpx.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
    gpx.set("xsi:schemaLocation", "http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd")
    metadata = SubElement(gpx, "metadata")
    SubElement(metadata, "name").text = "Rota proposta"
    # Waypoints
    for idx, cid in enumerate(cidades_ordenadas, 1):
        lat, lon = cid["coordenadas"]
        wpt = SubElement(gpx, "wpt")
        wpt.set("lat", str(lat))
        wpt.set("lon", str(lon))
        SubElement(wpt, "name").text = f"{cid['nome']} - {cid['estado']}"
        SubElement(wpt, "desc").text = f"Parada {idx}"
        SubElement(wpt, "type").text = "Cidade"
    # Track
    trk = SubElement(gpx, "trk")
    SubElement(trk, "name").text = "Rota"
    trkseg = SubElement(trk, "trkseg")
    for cid in cidades_ordenadas:
        lat, lon = cid["coordenadas"]
        trkpt = SubElement(trkseg, "trkpt")
        trkpt.set("lat", str(lat))
        trkpt.set("lon", str(lon))
    xml_str = tostring(gpx, encoding="unicode")
    dom = minidom.parseString(xml_str.encode('utf-8'))
    with open(nome_arquivo, "w", encoding="utf-8") as f:
        f.write(dom.toprettyxml(indent="  "))
    print(f"✅ GPX com rota salvo: {nome_arquivo}")

def salvar_csv_visao_geral(conexoes, nome_arquivo="visao_geral.csv"):
    """Salva CSV com todas as conexões (arestas) da visão geral."""
    with open(nome_arquivo, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["cidade1", "estado1", "cidade2", "estado2", "distancia_km", "tempo_min"])
        for conn in conexoes:
            writer.writerow([
                conn["cidade1"], conn["estado1"],
                conn["cidade2"], conn["estado2"],
                f"{conn['distancia']:.2f}", f"{conn['tempo']:.1f}"
            ])
    print(f"✅ CSV visão geral salvo: {nome_arquivo}")

def salvar_csv_proposta_rota(rota, distancias_tempos, nome_arquivo="proposta_rota.csv"):
    """
    rota: lista de cidades (dict com 'nome','estado','coordenadas') na ordem.
    distancias_tempos: lista de tuplas (dist_km, tempo_min) para cada aresta consecutiva.
    """
    with open(nome_arquivo, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["ordem", "cidade", "estado", "dist_acum_km", "tempo_acum_min"])
        dist_acum = 0.0
        tempo_acum = 0.0
        for i, cid in enumerate(rota):
            if i == 0:
                writer.writerow([i+1, cid["nome"], cid["estado"], "0.0", "0.0"])
            else:
                # Agora distancias_tempos é uma lista de tuplas
                d, t = distancias_tempos[i-1]
                dist_acum += d
                tempo_acum += t
                writer.writerow([i+1, cid["nome"], cid["estado"], f"{dist_acum:.2f}", f"{tempo_acum:.1f}"])
    print(f"✅ CSV rota proposta salvo: {nome_arquivo}")

def salvar_dot_visao_geral(conexoes, nome_arquivo="visao_geral.dot"):
    """Gera arquivo DOT com todas as arestas."""
    with open(nome_arquivo, "w", encoding="utf-8") as f:
        f.write("graph G {\n")
        f.write('  rankdir=LR;\n')
        f.write('  node [shape=circle, style=filled, fillcolor=lightblue];\n\n')
        for conn in conexoes:
            nome1 = f'"{conn["cidade1"]} ({conn["estado1"]})"'
            nome2 = f'"{conn["cidade2"]} ({conn["estado2"]})"'
            label = f'{conn["distancia"]:.0f}km, {conn["tempo"]:.0f}min'
            f.write(f'  {nome1} -- {nome2} [label="{label}"];\n')
        f.write("}\n")
    print(f"✅ DOT visão geral salvo: {nome_arquivo}")

def salvar_dot_proposta_rota(rota, distancias_tempos, nome_arquivo="proposta_rota.dot"):
    """Gera DOT com as arestas da rota (sequenciais)."""
    with open(nome_arquivo, "w", encoding="utf-8") as f:
        f.write("graph G {\n")
        f.write('  rankdir=LR;\n')
        f.write('  node [shape=circle, style=filled, fillcolor=lightgreen];\n\n')
        for i in range(len(rota)-1):
            c1 = rota[i]
            c2 = rota[i+1]
            nome1 = f'"{c1["nome"]} ({c1["estado"]})"'
            nome2 = f'"{c2["nome"]} ({c2["estado"]})"'
            d, t = distancias_tempos[i]   # agora é tupla
            label = f'{d:.0f}km, {t:.0f}min'
            f.write(f'  {nome1} -- {nome2} [label="{label}"];\n')
        f.write("}\n")
    print(f"✅ DOT rota proposta salvo: {nome_arquivo}")

# ========== CONSTRUÇÃO DA ROTA PROPOSTA ==========
def construir_rota(cidades_com_coords, distancias_dict, limite_km):
    """
    Constrói uma rota não circular com pelo menos 3 cidades,
    cuja distância total (soma das arestas) <= limite_km.
    Usa heurística gulosa a partir de cada cidade.
    Retorna (lista_de_cidades, lista_de_tuplas_(dist, tempo)_entre_elas) ou (None, None).
    """
    melhor_rota = []
    melhor_dist = 0.0
    melhores_arestas = []  # lista de tuplas (dist, tempo) para cada aresta

    for inicio in cidades_com_coords:
        rota = [inicio]
        dist_total = 0.0
        arestas = []  # armazena (dist, tempo) de cada aresta adicionada
        visitados = {(inicio["nome"], inicio["estado"])}

        while True:
            atual = rota[-1]
            candidatos = []
            for outra in cidades_com_coords:
                chave = (outra["nome"], outra["estado"])
                if chave in visitados:
                    continue
                d, t = obter_distancia_tempo(
                    atual["nome"], atual["estado"], atual["coordenadas"][0], atual["coordenadas"][1],
                    outra["nome"], outra["estado"], outra["coordenadas"][0], outra["coordenadas"][1],
                    distancias_dict
                )
                candidatos.append((outra, d, t))
            if not candidatos:
                break
            candidatos.sort(key=lambda x: x[1])
            adicionado = False
            for outra, d, t in candidatos:
                if dist_total + d <= limite_km:
                    rota.append(outra)
                    visitados.add((outra["nome"], outra["estado"]))
                    dist_total += d
                    arestas.append((d, t))   # guarda a tupla
                    adicionado = True
                    break
            if not adicionado:
                break

        if len(rota) >= 3:
            if len(rota) > len(melhor_rota) or (len(rota) == len(melhor_rota) and dist_total > melhor_dist):
                melhor_rota = rota
                melhor_dist = dist_total
                melhores_arestas = arestas   # lista de tuplas

    if len(melhor_rota) >= 3:
        return melhor_rota, melhores_arestas
    else:
        return None, None


# ========== FUNÇÃO PRINCIPAL ==========
def main():
    print("="*80)
    print("🌍 PROGRAMA DE ANÁLISE GEOGRÁFICA COM ROTEAMENTO")
    print("="*80)

    # Carregar cache
    cache = carregar_cache()
    print(f"📦 Cache carregado: {len(cache)} pares")

    # Ler CSV
    print("\n📖 Lendo arquivo cidades.csv...")
    try:
        with open("cidades.csv", "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            cidades = list(reader)
    except FileNotFoundError:
        print("❌ Arquivo cidades.csv não encontrado!")
        return

    print(f"📊 Total de cidades no CSV: {len(cidades)}")

    # Obter coordenadas
    cidades_com_coords = []
    cidades_sem_coords = []
    print("\n🌐 Consultando coordenadas (Nominatim)...")
    for idx, cid in enumerate(cidades, 1):
        nome = cid["nome"].strip()
        estado = cid["estado"].strip()
        print(f"🔍 [{idx}/{len(cidades)}] {nome} - {estado}")
        coords = consultar_coordenadas(nome, estado)
        if coords:
            cidades_com_coords.append({
                "nome": nome,
                "estado": estado,
                "coordenadas": coords
            })
        else:
            cidades_sem_coords.append({"nome": nome, "estado": estado})
        time.sleep(1)  # Respeitar política do Nominatim

    print(f"\n✅ Cidades com coordenadas: {len(cidades_com_coords)}")
    if cidades_sem_coords:
        print("❌ Cidades não encontradas:")
        for c in cidades_sem_coords:
            print(f"   - {c['nome']} ({c['estado']})")

    if not cidades_com_coords:
        print("❌ Nenhuma coordenada obtida. Encerrando.")
        return

    # ========== VISÃO GERAL ==========
    print("\n" + "="*80)
    print("📊 GERANDO VISÃO GERAL (conexões com distância < {} km)".format(DISTANCIA_CIDADES))
    print("="*80)

    conexoes_geral = []
    n = len(cidades_com_coords)
    # para o progresso
    total_iteracoes = n * (n - 1) // 2  # número total de iterações do loop interno
    iteracao_atual = 0
    
    for i in range(n):
        for j in range(i+1, n):
            iteracao_atual += 1
            # Calcula o progresso atual em porcentagem
            progresso_atual = int((iteracao_atual / total_iteracoes) * 100)

            # A cada 5% de progresso, mostra a porcentagem
            # Mostra pontos para preencher o gap
            pontos = '.' * progresso_atual
            print(f"{pontos}{progresso_atual}%", end='')

            # Mostra (j/n) a cada iteração do loop interno
            print(f"({j}/{n})", end='\r')
            sys.stdout.flush()  # Força a atualização da saída
            
            c1 = cidades_com_coords[i]
            c2 = cidades_com_coords[j]
            lat1, lon1 = c1["coordenadas"]
            lat2, lon2 = c2["coordenadas"]
            # Obter distância (com cache)
            dist, tempo = obter_distancia_tempo(
                c1["nome"], c1["estado"], lat1, lon1,
                c2["nome"], c2["estado"], lat2, lon2,
                cache
            )
            if dist < DISTANCIA_CIDADES:
                conexoes_geral.append({
                    "cidade1": c1["nome"],
                    "estado1": c1["estado"],
                    "cidade2": c2["nome"],
                    "estado2": c2["estado"],
                    "distancia": dist,
                    "tempo": tempo
                })
            # Pequeno delay para não sobrecarregar OSRM
            time.sleep(0.2)
    print("100%")
    # Salvar cache após todas as consultas
    salvar_cache(cache)
    print(f"💾 Cache atualizado com {len(cache)} pares.")

    # Gerar arquivos da visão geral
    criar_gpx_waypoints(cidades_com_coords, "visao_geral.gpx", "Visão Geral - Cidades")
    salvar_csv_visao_geral(conexoes_geral, "visao_geral.csv")
    if conexoes_geral:
        salvar_dot_visao_geral(conexoes_geral, "visao_geral.dot")
    else:
        print("⚠️ Nenhuma conexão encontrada para a visão geral.")

    # Estatísticas da visão geral
    if conexoes_geral:
        print(f"\n📈 Visão geral: {len(conexoes_geral)} conexões")
        dists = [c["distancia"] for c in conexoes_geral]
        print(f"   Distância média: {sum(dists)/len(dists):.1f} km")
        print(f"   Menor: {min(dists):.1f} km, Maior: {max(dists):.1f} km")

    # ========== PROPOSTA DE ROTA ==========
    print("\n" + "="*80)
    print(f"🛣️  GERANDO PROPOSTA DE ROTA (limite {DISTANCIA_VIAGEM} km, mínimo 3 cidades)")
    print("="*80)

    # Para a rota, usamos as distâncias já no cache (ou consultamos se necessário)
    # A função construir_rota já chama obter_distancia_tempo que usa cache e consulta se faltar.
    rota, tempos_entre = construir_rota(cidades_com_coords, cache, DISTANCIA_VIAGEM)

    if rota is None:
        print("❌ Não foi possível encontrar uma rota com pelo menos 3 cidades dentro do limite.")
    else:
        print(f"✅ Rota encontrada com {len(rota)} cidades:")
        for i, cid in enumerate(rota):
            print(f"   {i+1}. {cid['nome']} ({cid['estado']})")
        # Salvar arquivos da rota
        criar_gpx_com_rota(rota, "proposta_rota.gpx")
        salvar_csv_proposta_rota(rota, tempos_entre, "proposta_rota.csv")
        salvar_dot_proposta_rota(rota, tempos_entre, "proposta_rota.dot")

    print("\n" + "="*80)
    print("🎉 PROCESSO CONCLUÍDO!")
    print("Arquivos gerados:")
    print("   📍 visao_geral.gpx, visao_geral.csv, visao_geral.dot")
    print("   🛣️  proposta_rota.gpx, proposta_rota.csv, proposta_rota.dot")
    print("   💾 cache_distancia.csv (contém todas as distâncias/tempos consultados)")
    print("\nPara visualizar o grafo com Graphviz:")
    print("   dot -Tpng visao_geral.dot -o visao_geral.png")
    print("   dot -Tpng proposta_rota.dot -o proposta_rota.png")

if __name__ == "__main__":
    main()