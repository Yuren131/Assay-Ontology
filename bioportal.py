import requests
import re
import csv
import os

API_KEY = "5aec86a0-a51b-4df2-b2f2-cde6314e2f54"
BASE_URL = "https://data.bioontology.org"

HEADERS = {
    "Authorization": f"apikey token={API_KEY}",
    "Accept": "application/json"
}

# Lancen平台配置
LANCEN_BASE_URL = "https://aip.lanceninfo.com"

# Cookie文件路径
COOKIE_FILE_PATH = os.path.join(os.path.dirname(__file__), "cookies.txt")

# Lancen平台认证Cookie（从文件或手动设置）
LANCEN_COOKIE = ""

# 翻译表文件路径
TRANSLATION_TABLE_PATH = os.path.join(os.path.dirname(__file__), "assay_translations.csv")

# 翻译对照表 - 格式: Original_Name -> Standard_Name
TRANSLATION_MAP = {}


def load_translation_table():
    """从CSV文件加载翻译对照表"""
    global TRANSLATION_MAP
    TRANSLATION_MAP = {}

    if not os.path.exists(TRANSLATION_TABLE_PATH):
        print(f"Translation table not found: {TRANSLATION_TABLE_PATH}")
        return False

    try:
        with open(TRANSLATION_TABLE_PATH, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            count = 0
            for row in reader:
                # 格式: Original_Name,Standard_Name,Common_Name
                # 使用第三列Common_Name（行业常用名称）进行搜索
                if len(row) >= 3:
                    original = row[0].strip()
                    common = row[2].strip()
                    if original and common and not original.startswith('#'):
                        TRANSLATION_MAP[original] = common
                        count += 1
        print(f"Loaded {count} translation pairs from CSV")
        return True
    except Exception as e:
        print(f"Error loading translation table: {e}")
        return False


def get_standard_name(template_name: str) -> str:
    """
    获取模板的标准名称
    如果在翻译表中找到，返回Standard_Name；否则返回原始名称
    """
    if not TRANSLATION_MAP:
        load_translation_table()
    return TRANSLATION_MAP.get(template_name, template_name)


def normalize_assay_name(template_name: str) -> str:
    """
    将原始模板名称标准化为规范英文名称
    返回标准化后的名称
    """
    # 确保翻译表已加载
    if not TRANSLATION_MAP:
        load_translation_table()

    result = template_name

    # 按长度降序排列key，确保先匹配长的词
    sorted_keys = sorted(TRANSLATION_MAP.keys(), key=len, reverse=True)

    for original in sorted_keys:
        standard = TRANSLATION_MAP[original]
        result = result.replace(original, standard)

    # 清理多余空格和特殊字符
    result = re.sub(r'\s+', ' ', result)
    result = result.strip()

    return result


def translate_to_english(template_name: str) -> str:
    """
    将模板名称翻译成英文（兼容旧接口）
    """
    return normalize_assay_name(template_name)


def set_lancen_cookie(cookie: str):
    """设置Lancen平台的认证cookie（手动设置）"""
    global LANCEN_COOKIE
    LANCEN_COOKIE = cookie


def load_cookie_from_file():
    """从cookies.txt文件加载Cookie"""
    global LANCEN_COOKIE

    if not os.path.exists(COOKIE_FILE_PATH):
        return False

    try:
        with open(COOKIE_FILE_PATH, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        cookie_parts = []
        for line in lines:
            line = line.strip()
            # 跳过注释和空行
            if not line or line.startswith('#'):
                continue
            # 格式: name=value
            if '=' in line:
                cookie_parts.append(line.strip())

        if cookie_parts:
            LANCEN_COOKIE = '; '.join(cookie_parts)
            print(f"Loaded {len(cookie_parts)} cookie items from file")
            return True
        return False
    except Exception as e:
        print(f"Error loading cookie file: {e}")
        return False


# 启动时尝试从文件加载Cookie
load_cookie_from_file()


def get_assay_templates():
    """从Lancen平台获取assay模板列表"""
    if not LANCEN_COOKIE:
        raise Exception("请先配置Lancen平台的Cookie")

    headers = {
        "Cookie": LANCEN_COOKIE,
        "Accept": "application/json"
    }
    resp = requests.get(
        f"{LANCEN_BASE_URL}/api/assay/template/list",
        headers=headers,
        timeout=30
    )
    resp.raise_for_status()
    data = resp.json()

    if not data.get("success"):
        raise Exception(data.get("message", "获取模板列表失败"))

    templates = data.get("data", [])
    # 只返回关键字段，减小数据量
    result = []
    for t in templates:
        result.append({
            "templateId": t.get("templateId"),
            "templateName": t.get("templateName"),
            "assayCategory": t.get("assayCategory"),
            "assayType": t.get("assayType"),
        })
    return result


def get_assay_template_detail(template_id: int):
    """从Lancen平台获取单个模板详情"""
    if not LANCEN_COOKIE:
        raise Exception("请先配置Lancen平台的Cookie")

    headers = {
        "Cookie": LANCEN_COOKIE,
        "Accept": "application/json"
    }
    resp = requests.get(
        f"{LANCEN_BASE_URL}/api/assay/template/{template_id}",
        headers=headers,
        timeout=30
    )
    resp.raise_for_status()
    data = resp.json()

    if not data.get("success"):
        raise Exception(data.get("message", "获取模板详情失败"))

    return data.get("data", {})


def search_terms(query, pagesize=50, page=1):
    """搜索 assay 相关术语"""
    params = {
        "q": query,
        "pagesize": pagesize,
        "page": page,
        "include": "prefLabel,synonym,definition"
    }
    try:
        resp = requests.get(f"{BASE_URL}/search", headers=HEADERS, params=params, timeout=15)
        if resp.status_code == 400:
            print(f"BioPortal API key invalid or rate limited. Status: {resp.status_code}")
            return {"results": [], "total": 0, "error": "BioPortal API不可用，请稍后重试"}
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.RequestException as e:
        print(f"BioPortal API error: {e}")
        return {"results": [], "total": 0, "error": str(e)}

    results = []
    for item in data.get("collection", []):
        links = item.get("links", {})
        ontology_url = links.get("ontology", "")
        ontology_acronym = ""
        if ontology_url:
            ontology_acronym = ontology_url.split("/ontologies/")[-1] if "/ontologies/" in ontology_url else ""
        results.append({
            "id": item.get("@id"),
            "prefLabel": item.get("prefLabel"),
            "synonym": item.get("synonym", []),
            "definition": item.get("definition", []),
            "ontology": {"name": "", "acronym": ontology_acronym},
        })
    return {
        "results": results,
        "total": data.get("totalCount", 0),
        "page": page,
        "pagesize": pagesize
    }


def get_term_details(ontology_acronym, term_id):
    """获取术语详细信息"""
    encoded_id = requests.utils.quote(term_id, safe="")
    url = f"{BASE_URL}/ontologies/{ontology_acronym}/classes/{encoded_id}"
    params = {"include": "prefLabel,synonym,definition,parents,children"}
    resp = requests.get(url, headers=HEADERS, params=params)
    resp.raise_for_status()
    data = resp.json()

    return {
        "id": data.get("@id"),
        "prefLabel": data.get("prefLabel"),
        "synonym": data.get("synonym", []),
        "definition": data.get("definition", []),
        "parents": data.get("parents", []),
        "children": data.get("children", []),
        "ontology": data.get("links", {}).get("ontology", "")
    }


def get_ontology_info(ontology_acronym):
    """获取 ontology 信息"""
    url = f"{BASE_URL}/ontologies/{ontology_acronym}"
    resp = requests.get(url, headers=HEADERS)
    resp.raise_for_status()
    data = resp.json()
    return {
        "acronym": data.get("acronym"),
        "name": data.get("name"),
        "description": data.get("description")
    }


def match_ontology_for_template(template_name: str, max_results: int = 5):
    """
    根据模板名称搜索匹配的ontology术语
    使用BioPortal搜索API进行模糊匹配
    """
    # 获取标准名称
    standard_name = get_standard_name(template_name)

    # 用标准名称搜索BioPortal
    search_query = standard_name

    # 提取关键词用于匹配
    keywords = search_query.replace("Assay", "").replace(" assay", "").strip()

    if not keywords:
        keywords = search_query

    # 搜索BioPortal
    try:
        result = search_terms(keywords, pagesize=max_results * 2)
    except Exception as e:
        print(f"Search failed: {e}")
        return []

    if "error" in result:
        print(f"BioPortal error: {result.get('error')}")
        return []

    matches = []
    for item in result.get("results", []):
        # 计算简单相关性分数
        pref_label = item.get("prefLabel", "").lower()
        standard_lower = standard_name.lower()
        template_lower = template_name.lower()

        score = 0
        all_query_words = set(
            standard_lower.replace("-", " ").replace("/", " ").split() +
            template_lower.replace("-", " ").replace("/", " ").split()
        )
        label_words = pref_label.replace("-", " ").replace("/", " ").split()

        for qw in all_query_words:
            if len(qw) < 2:
                continue
            for lw in label_words:
                if qw in lw or lw in qw:
                    score += 1

        matches.append({
            "ontologyId": item.get("id"),
            "prefLabel": item.get("prefLabel"),
            "definition": item.get("definition", [None])[0] if item.get("definition") else None,
            "synonyms": item.get("synonym", [])[:3],
            "ontologyName": item.get("ontology", {}).get("name"),
            "ontologyAcronym": item.get("ontology", {}).get("acronym"),
            "score": score,
        })

    # 按分数排序
    matches.sort(key=lambda x: x["score"], reverse=True)

    # 返回分数大于0的结果，或返回前N个结果
    scored = [m for m in matches if m["score"] > 0]
    if scored:
        return scored[:max_results]
    return matches[:max_results]


# 启动时加载翻译表
load_translation_table()
