import csv
import time
import requests
import math
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from collections import defaultdict

DISTANCIA_CIDADES = 250 

def calcular_distancia_haversine(lat1, lon1, lat2, lon2):
    """
    Calcula a distância geográfica entre dois pontos usando a fórmula de Haversine
    Retorna a distância em quilômetros
    """
    R = 6371  # Raio da Terra em quilômetros
    
    # Converter para radianos
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)
    
    # Diferenças
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    
    # Fórmula de Haversine
    a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    
    distancia = R * c
    return distancia

def consultar_coordenadas(cidade, estado):
    """Consulta coordenadas de uma cidade usando Nominatim API"""
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": f"{cidade}, {estado}, Brasil",
        "format": "json",
        "limit": 1,
        "accept-language": "pt"
    }
    headers = {
        "User-Agent": "ConsultaGPX/1.0 (contato@exemplo.com)"
    }
    
    try:
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        dados = response.json()
        
        if dados:
            lat = float(dados[0]["lat"])
            lon = float(dados[0]["lon"])
            return lat, lon
        else:
            print(f"❌ Cidade não encontrada: {cidade} - {estado}")
            return None
    except Exception as e:
        print(f"⚠️ Erro ao consultar {cidade}: {str(e)}")
        return None

def criar_gpx(cidades_com_coords, nome_arquivo="cidades.gpx"):
    """Cria arquivo GPX a partir da lista de cidades e coordenadas"""
    
    gpx = Element("gpx")
    gpx.set("version", "1.1")
    gpx.set("creator", "Script Python - Consulta Nominatim")
    gpx.set("xmlns", "http://www.topografix.com/GPX/1/1")
    gpx.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
    gpx.set("xsi:schemaLocation", "http://www.topografix.com/GPX/1/1 http://www.topografix.com/GPX/1/1/gpx.xsd")
    
    # Metadata
    metadata = SubElement(gpx, "metadata")
    nome = SubElement(metadata, "name")
    nome.text = "Cidades consultadas do CSV"
    desc = SubElement(metadata, "desc")
    desc.text = f"Total de {len(cidades_com_coords)} cidades encontradas"
    
    # Waypoints
    for idx, cidade_info in enumerate(cidades_com_coords, 1):
        lat, lon = cidade_info["coordenadas"]
        wpt = SubElement(gpx, "wpt")
        wpt.set("lat", str(lat))
        wpt.set("lon", str(lon))
        
        nome_elem = SubElement(wpt, "name")
        nome_elem.text = f"{cidade_info['nome']} - {cidade_info['estado']}"
        
        desc_elem = SubElement(wpt, "desc")
        desc_elem.text = f"Cidade: {cidade_info['nome']}, Estado: {cidade_info['estado']}"
        
        type_elem = SubElement(wpt, "type")
        type_elem.text = "Cidade"
        
        cmt_elem = SubElement(wpt, "cmt")
        cmt_elem.text = f"Ponto {idx} de {len(cidades_com_coords)}"
    
    # Converter para string e formatar
    xml_str = tostring(gpx, encoding="unicode")
    dom = minidom.parseString(xml_str.encode('utf-8'))
    xml_formatado = dom.toprettyxml(indent="  ")
    
    with open(nome_arquivo, "w", encoding="utf-8") as f:
        f.write(xml_formatado)
    
    print(f"✅ Arquivo GPX salvo como: {nome_arquivo}")

def calcular_todas_distancias(cidades_com_coords):
    """Calcula distâncias entre todos os pares de cidades"""
    n = len(cidades_com_coords)
    distancias = []
    
    print("\n📊 Calculando distâncias entre cidades...")
    
    for i in range(n):
        for j in range(i + 1, n):
            cidade1 = cidades_com_coords[i]
            cidade2 = cidades_com_coords[j]
            
            lat1, lon1 = cidade1["coordenadas"]
            lat2, lon2 = cidade2["coordenadas"]
            
            distancia = calcular_distancia_haversine(lat1, lon1, lat2, lon2)
            
            if distancia < DISTANCIA_CIDADES:  # Filtro de distâncias
                distancias.append({
                    "cidade1": cidade1["nome"],
                    "estado1": cidade1["estado"],
                    "cidade2": cidade2["nome"],
                    "estado2": cidade2["estado"],
                    "distancia": distancia
                })
    
    return distancias

def exibir_grafo(distancias):
    """Exibe o grafo de conexões entre cidades com menos de DISTANCIA_CIDADES km"""
    if not distancias:
        print(f"\n⚠️ Nenhum par de cidades com distância inferior a {DISTANCIA_CIDADES}km encontrado!")
        return
    
    # Ordenar por distância
    distancias_ordenadas = sorted(distancias, key=lambda x: x["distancia"])
    
    print("\n" + "="*80)
    print(f"📊 GRAFO DE CONEXÕES ENTRE CIDADES (< {DISTANCIA_CIDADES}km)")
    print("="*80)
    print(f"\nTotal de conexões encontradas: {len(distancias)}")
    print(f"Distância média: {sum(d['distancia'] for d in distancias)/len(distancias):.1f} km")
    print(f"Menor distância: {distancias_ordenadas[0]['distancia']:.1f} km")
    print(f"Maior distância: {distancias_ordenadas[-1]['distancia']:.1f} km")
    
    # Exibir conexões agrupadas por estado
    print("\n" + "-"*80)
    print("📋 CONEXÕES (ordenadas por distância):")
    print("-"*80)
    
    for idx, conn in enumerate(distancias_ordenadas, 1):
        print(f"{idx:2d}. {conn['cidade1']} ({conn['estado1']}) ←→ {conn['cidade2']} ({conn['estado2']})")
        print(f"     📍 Distância: {conn['distancia']:.1f} km")
    
    # Estatísticas por cidade (grau do vértice)
    print("\n" + "-"*80)
    print("📈 GRAU DE CONEXÕES POR CIDADE:")
    print("-"*80)
    
    conexoes_por_cidade = defaultdict(int)
    for conn in distancias:
        conexoes_por_cidade[f"{conn['cidade1']} ({conn['estado1']})"] += 1
        conexoes_por_cidade[f"{conn['cidade2']} ({conn['estado2']})"] += 1
    
    # Ordenar por número de conexões (decrescente)
    cidades_ordenadas = sorted(conexoes_por_cidade.items(), key=lambda x: x[1], reverse=True)
    
    for cidade, num_conexoes in cidades_ordenadas:
        print(f"   {cidade}: {num_conexoes} conexão(ões)")
    
    # Matriz de adjacência simplificada (apenas cidades que aparecem)
    if len(distancias) <= 30:  # Só mostrar matriz se não for muito grande
        print("\n" + "-"*80)
        print("🔗 MATRIZ DE ADJACÊNCIA (cidades com conexões):")
        print("-"*80)
        
        # Lista única de cidades
        cidades_unicas = list(conexoes_por_cidade.keys())
        
        if len(cidades_unicas) <= 15:  # Limitar para legibilidade
            # Cabeçalho
            print(f"\n{'Cidade':<35}", end="")
            for cidade in cidades_unicas:
                print(f"{cidade[:10]:<12}", end="")
            print()
            
            # Matriz
            for c1 in cidades_unicas:
                print(f"{c1[:35]:<35}", end="")
                for c2 in cidades_unicas:
                    # Verificar se existe conexão
                    conexao = any(
                        (conn['cidade1'] == c1.split()[0] and conn['cidade2'] == c2.split()[0]) or
                        (conn['cidade1'] == c2.split()[0] and conn['cidade2'] == c1.split()[0])
                        for conn in distancias if c1 != c2
                    )
                    simbolo = "•" if conexao else " "
                    print(f"{simbolo:<12}", end="")
                print()
        else:
            print("\n   Muitas cidades para exibir matriz completa.")
    
    # Dados para visualização em ferramentas externas
    print("\n" + "-"*80)
    print("💾 DADOS PARA VISUALIZAÇÃO EXTERNA:")
    print("-"*80)
    
    # Formato para Gephi (CSV de arestas)
    with open("conexoes_cidades.csv", "w", encoding="utf-8") as f:
        f.write("cidade1,estado1,cidade2,estado2,distancia_km\n")
        for conn in distancias_ordenadas:
            f.write(f"{conn['cidade1']},{conn['estado1']},{conn['cidade2']},{conn['estado2']},{conn['distancia']:.2f}\n")
    print("   ✅ Arquivo 'conexoes_cidades.csv' criado (para Gephi, Cytoscape, etc.)")
    
    # Formato para Graphviz (DOT)
    with open("grafo_cidades.dot", "w", encoding="utf-8") as f:
        f.write("graph G {\n")
        f.write('  rankdir=LR;\n')
        f.write('  node [shape=circle, style=filled, fillcolor=lightblue];\n\n')
        
        for conn in distancias_ordenadas:
            nome1 = f'"{conn["cidade1"]} ({conn["estado1"]})"'
            nome2 = f'"{conn["cidade2"]} ({conn["estado2"]})"'
            f.write(f'  {nome1} -- {nome2} [label="{conn["distancia"]:.0f}km"];\n')
        
        f.write("}\n")
    print("   ✅ Arquivo 'grafo_cidades.dot' criado (para Graphviz)")

def main():
    print("="*80)
    print("🌍 PROGRAMA DE ANÁLISE GEOGRÁFICA DE CIDADES")
    print("="*80)
    
    # Lista para armazenar resultados
    cidades_com_coords = []
    cidades_sem_coords = []
    
    # Ler CSV
    print("\n📖 Lendo arquivo cidades.csv...")
    try:
        with open("cidades.csv", "r", encoding="utf-8") as arquivo:
            leitor = csv.DictReader(arquivo)
            cidades = list(leitor)
    except FileNotFoundError:
        print("❌ Arquivo cidades.csv não encontrado!")
        return
    
    print(f"📊 Total de cidades no CSV: {len(cidades)}")
    print("🌐 Consultando coordenadas (pode levar alguns minutos)...\n")
    
    # Consultar cada cidade
    for idx, cidade in enumerate(cidades, 1):
        nome = cidade["nome"].strip()
        estado = cidade["estado"].strip()
        
        print(f"🔍 [{idx}/{len(cidades)}] Consultando: {nome} - {estado}")
        
        coords = consultar_coordenadas(nome, estado)
        
        if coords:
            cidades_com_coords.append({
                "nome": nome,
                "estado": estado,
                "coordenadas": coords
            })
        else:
            cidades_sem_coords.append({
                "nome": nome,
                "estado": estado
            })
        
        # Aguarda entre consultas
        time.sleep(1)
    
    # Estatísticas
    print(f"\n📈 Resumo da consulta:")
    print(f"   ✅ Cidades encontradas: {len(cidades_com_coords)}")
    print(f"   ❌ Cidades não encontradas: {len(cidades_sem_coords)}")
    
    if cidades_sem_coords:
        print("\n   Cidades não encontradas:")
        for cidade in cidades_sem_coords:
            print(f"      - {cidade['nome']} ({cidade['estado']})")
    
    # Criar GPX
    if cidades_com_coords:
        criar_gpx(cidades_com_coords)
        
        # Calcular distâncias e exibir grafo
        distancias = calcular_todas_distancias(cidades_com_coords)
        exibir_grafo(distancias)
        
        print("\n" + "="*80)
        print("🎉 PROCESSO CONCLUÍDO COM SUCESSO!")
        print("="*80)
        print("\nArquivos gerados:")
        print("   📍 cidades.gpx - Pontos das cidades no formato GPS")
        print("   📊 conexoes_cidades.csv - Tabela de conexões (para análise)")
        print("   🕸️  grafo_cidades.dot - Grafo para visualização no Graphviz")
        print("\nPara visualizar o grafo com Graphviz:")
        print("   dot -Tpng grafo_cidades.dot -o grafo_cidades.png")
    else:
        print("❌ Nenhuma coordenada encontrada, operação cancelada.")

if __name__ == "__main__":
    main()
