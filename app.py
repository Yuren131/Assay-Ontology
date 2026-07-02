from flask import Flask, render_template, request, jsonify
import os
import bioportal

app = Flask(__name__)

# Cookie文件路径
COOKIE_FILE = os.path.join(os.path.dirname(__file__), "cookies.txt")


@app.route("/")
def index():
    return render_template("index.html")


# ============== Lancen平台 API ==============

@app.route("/api/lancen/status")
def lancen_status():
    """检查Cookie配置状态"""
    cookie_file_exists = os.path.exists(COOKIE_FILE)
    has_cookie = bool(bioportal.LANCEN_COOKIE)
    return jsonify({
        "cookieFileExists": cookie_file_exists,
        "hasCookie": has_cookie
    })


@app.route("/api/lancen/config", methods=["POST"])
def configure_lancen():
    """配置Lancen平台的Cookie"""
    data = request.get_json()
    cookie = data.get("cookie", "")
    if not cookie:
        return jsonify({"success": False, "error": "Cookie不能为空"}), 400

    bioportal.set_lancen_cookie(cookie)
    return jsonify({"success": True, "message": "Cookie配置成功"})


@app.route("/api/lancen/load-cookie-file", methods=["POST"])
def load_cookie_file():
    """从cookies.txt文件加载Cookie"""
    success = bioportal.load_cookie_from_file()
    if success:
        return jsonify({"success": True, "message": "Cookie文件加载成功"})
    return jsonify({"success": False, "error": "cookies.txt文件不存在或格式错误"}), 400


@app.route("/api/lancen/templates")
def get_templates():
    """获取Lancen平台的assay模板列表"""
    try:
        templates = bioportal.get_assay_templates()
        return jsonify({"success": True, "data": templates})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/lancen/match/<int:template_id>")
def match_template(template_id):
    """获取指定模板的ontology匹配"""
    try:
        # 获取模板详情
        template = bioportal.get_assay_template_detail(template_id)
        template_name = template.get("templateName", "")

        if not template_name:
            return jsonify({"success": False, "error": "模板名称为空"}), 400

        # 获取标准名称
        standard_name = bioportal.get_standard_name(template_name)

        # 搜索匹配的ontology术语
        matches = bioportal.match_ontology_for_template(template_name, max_results=5)

        return jsonify({
            "success": True,
            "data": {
                "template": {
                    "templateId": template.get("templateId"),
                    "templateName": template_name,
                    "standardName": standard_name,
                    "assayType": template.get("assayType"),
                },
                "matches": matches
            }
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ============== BioPortal API ==============

@app.route("/api/search")
def search():
    query = request.args.get("q", "")
    if not query:
        return jsonify({"results": [], "total": 0})

    page = int(request.args.get("page", 1))
    try:
        result = bioportal.search_terms(query, page=page)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/term/<ontology>/<path:term_id>")
def term_details(ontology, term_id):
    try:
        import urllib.parse
        decoded_id = urllib.parse.unquote(term_id)
        details = bioportal.get_term_details(ontology, decoded_id)
        return jsonify(details)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)
