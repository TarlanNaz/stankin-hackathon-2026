"""Local web application for comparing linear business processes."""

import argparse
import json
import math
import mimetypes
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1] / "alpha-bank"
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from app.defense import CONTENT_TYPE as PPTX_TYPE, comparison_deck
from check_order import analyze_checks
from pilot_batch import build_pilot, profile_from, run_batch
from queue_events import analyze_queue_events
from process_model import InputError, compare, compare_validated, metrics, validate_source
from recommendations.recommendations import analyze_process
from scenario_adapter import scenario_from_selection

WEB = ROOT / "web"
EXAMPLES = ROOT / "examples"
EXAMPLE_PROCESSES = {p.stem: json.loads(p.read_text("utf-8-sig")) for p in sorted(EXAMPLES.glob("P*.json"))}
EXAMPLE_CATALOG = [
    {"file": file, "id": process["process_id"], "name": process["name"], "step_count": len(process["steps"]),
     "cycle_minutes": metrics(process["steps"], process)["cycle_minutes"]}
    for file, process in EXAMPLE_PROCESSES.items()
]
ASSETS = {"/": WEB / "index.html", **{"/" + name: WEB / name for name in
          ("app.css", "app.js", "views.js", "editor.js", "dom.js", "optimization.js", "pilot-queues.js", "pilot-batch.js")}}
ASSETS.update({"/examples/" + p.name: p for p in EXAMPLES.glob("*.json")})
ASSETS["/demo/check-outcomes.json"] = ROOT / "demo" / "check-outcomes.json"
ASSETS["/demo/queue-events-P002.json"] = ROOT / "demo" / "queue-events-P002.json"
MAX_BODY = 2 * 1024 * 1024


def read_json(raw):
    def finite(token):
        value = float(token)
        if not math.isfinite(value):
            raise InputError("JSON: число должно быть конечным.")
        return value

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InputError(f"JSON: поле {key} встречается дважды.")
            result[key] = value
        return result

    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique, parse_float=finite, parse_constant=finite)
    except json.JSONDecodeError as error:
        raise InputError(f"Некорректный JSON, строка {error.lineno}, столбец {error.colno}.") from error
    except UnicodeDecodeError as error:
        raise InputError("Файл должен быть сохранён в UTF-8.") from error


def dispatch(path, data):
    if path == "/api/pilot-batch":
        return run_batch(data, read_json)
    if path == "/api/check-order":
        profile = data.get("profile") if isinstance(data, dict) else None
        if isinstance(profile, str):
            profile = read_json(profile.encode("utf-8"))
        return analyze_checks(profile)
    if not isinstance(data, dict) or "process" not in data:
        raise InputError("Передайте исходный JSON в поле process.")
    process = data["process"]
    if isinstance(process, str):
        process = read_json(process.encode("utf-8"))
    if path in ("/api/compare", "/api/defense-deck"):
        scenario = data.get("scenario")
        if isinstance(scenario, str):
            scenario = read_json(scenario.encode("utf-8"))
            if scenario is None:
                raise InputError("Сценарий должен содержать объект JSON.")
        result = compare(process, scenario)
        return comparison_deck(process, result) if path == "/api/defense-deck" else result
    validate_source(process)
    if path == "/api/open":
        baseline = compare_validated(process, data.get("scenario"))
        report = analyze_process(process)
        example = next((name for name, original in EXAMPLE_PROCESSES.items() if process == original), None)
        return {"process": process, "report": report, "comparison": baseline, "examples": EXAMPLE_CATALOG,
                "current_example": example, "example_scenario": "scenario_P001_to_be" if example == "P001" else None}
    report = analyze_process(process)
    if path == "/api/queue-events":
        log = data.get("log")
        return analyze_queue_events(process, report, read_json(log.encode("utf-8")) if isinstance(log, str) else log)
    if path == "/api/pilot":
        plan = build_pilot(process, report, data)
        plan["profile"] = profile_from(process, data)
        return plan
    scenario = scenario_from_selection(process, report, data.get("selected"))
    if "comparison_context" in data:
        scenario["comparison_context"] = data["comparison_context"]
    return compare_validated(process, scenario)


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, status, data):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.respond(status, "application/json; charset=utf-8", body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path not in ASSETS:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        asset = ASSETS[path]
        content_type = "text/javascript" if asset.suffix == ".js" else mimetypes.guess_type(asset.name)[0]
        self.respond(HTTPStatus.OK, content_type + "; charset=utf-8", asset.read_bytes())

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in {"/api/open", "/api/compare", "/api/defense-deck", "/api/propose", "/api/pilot", "/api/pilot-batch", "/api/check-order", "/api/queue-events"}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            limit = 4 * MAX_BODY if path == "/api/pilot-batch" else MAX_BODY
            if not 0 < length <= limit:
                self.json_response(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": f"Пустой запрос или превышен лимит {limit // 1048576} МБ."})
                return
            result = dispatch(path, read_json(self.rfile.read(length)))
            if path == "/api/defense-deck":
                self.respond(HTTPStatus.OK, PPTX_TYPE, result)
            else:
                self.json_response(HTTPStatus.OK, result)
        except (ValueError, RecursionError, OverflowError) as error:
            message = str(error) if isinstance(error, InputError) else "Проверьте размер и вложенность значений JSON."
            self.json_response(HTTPStatus.BAD_REQUEST, {"error": message})


def main():
    parser = argparse.ArgumentParser(description="Анализ и сравнение бизнес-процессов")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
