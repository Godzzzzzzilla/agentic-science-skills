#!/usr/bin/env python3
"""Source ingestion and extraction for the p2 figure/slide skills.

Standard library only. Every extracted item carries a verifiable source anchor
(file, line, character span, verbatim quote) whenever the source makes one
available. Missing facts stay `not_reported`; nothing is invented.
"""
import csv
import io
import json
import os
import re
import zipfile
from pathlib import Path

TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".yaml", ".yml",
            ".xml", ".tex", ".html", ".htm", ".rst", ".log"}

CN_VERBS = [
    ("抑制", "inhibits"), ("激活", "activates"), ("促进", "promotes"),
    ("磷酸化", "phosphorylates"), ("去磷酸化", "dephosphorylates"),
    ("结合", "binds"), ("调控", "regulates"), ("负调控", "represses"),
    ("导致", "leads_to"), ("引起", "causes"), ("转化为", "converts_to"),
    ("转换成", "converts_to"), ("转运", "transports"), ("表达", "expresses"),
    ("分泌", "secretes"), ("降解", "degrades"), ("稳定", "stabilizes"),
    ("定位到", "localizes_to"), ("进入", "enters"), ("作用于", "acts_on"),
    ("连接", "connects"), ("组装", "assembles"), ("形成", "forms"),
    ("催化", "catalyzes"), ("介导", "mediates"), ("识别", "recognizes"),
    ("标记", "labels"), ("捕获", "captures"), ("释放", "releases"),
    ("增强", "enhances"), ("减弱", "attenuates"), ("阻断", "blocks"),
]
EN_VERBS = [
    ("inhibits", "inhibits"), ("inhibited", "inhibits"), ("activates", "activates"),
    ("activated", "activates"), ("promotes", "promotes"), ("promoted", "promotes"),
    ("phosphorylates", "phosphorylates"), ("binds", "binds"), ("bound", "binds"),
    ("regulates", "regulates"), ("represses", "represses"), ("leads to", "leads_to"),
    ("causes", "causes"), ("converts to", "converts_to"), ("transports", "transports"),
    ("expresses", "expresses"), ("secretes", "secretes"), ("degrades", "degrades"),
    ("stabilizes", "stabilizes"), ("localizes to", "localizes_to"), ("enters", "enters"),
    ("acts on", "acts_on"), ("connects", "connects"), ("assembles", "assembles"),
    ("forms", "forms"), ("catalyzes", "catalyzes"), ("mediates", "mediates"),
    ("recognizes", "recognizes"), ("labels", "labels"), ("captures", "captures"),
    ("releases", "releases"), ("enhances", "enhances"), ("attenuates", "attenuates"),
    ("blocks", "blocks"), ("targets", "targets"),
]
VERB_MAP = dict(CN_VERBS + EN_VERBS)
INHIBIT_TYPES = {"inhibits", "represses", "blocks", "attenuates", "degrades"}
STOP_TERMS = {
    "研究", "结果", "方法", "结论", "背景", "讨论", "摘要", "引言", "材料", "实验",
    "分析", "数据", "图", "表", "我们", "本文", "该研究", "作者", "文献", "模型",
    "the", "this", "that", "with", "from", "were", "was", "are", "and", "for",
    "results", "methods", "discussion", "abstract", "introduction", "figure",
    "table", "study", "paper", "data", "using", "here", "these", "those",
}


def read_text(path, limit=600000):
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore")[:limit]
    except Exception:
        return ""


def clean_space(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def clean_term(s, maxlen=28):
    s = clean_space(s)
    s = s.strip('"“”‘’\'()（）[]【】,，.。;；:：-—_ ')
    s = re.sub(r"^(研究表明|结果显示|我们发现|进一步发现|进一步|因此|然而|同时|此外|其中|"
               r"通过|利用|采用|使用|观察|检测|发现|证明|表明|提示|"
               r"increased|decreased|reduced|enhanced|improved|promoted|inhibited)+", "", s, flags=re.I)
    s = re.sub(r"(可以|能够|显著|明显|直接|主要|共同|随后|然后|并且|从而|进而|的|了|着|过)+$", "", s)
    s = re.sub(r"^(the|a|an)\s+", "", s, flags=re.I)
    return s[:maxlen].strip()


def is_bad_term(s):
    s = clean_term(s)
    if len(s) < 2 or len(s) > 40:
        return True
    if s.lower() in STOP_TERMS:
        return True
    if re.fullmatch(r"[\d\s.,%+\-]+", s):
        return True
    if re.search(r"[。！？!?；;]", s):
        return True
    if s.startswith(("http", "www.", "doi:", "10.")):
        return True
    return False


def _sentence_units(text):
    """Yield (sentence, start_offset), splitting Chinese and English sentences."""
    pattern = re.compile(r"[^。！？!?；;\n]+?(?:[。！？!?；;]|(?<=[.!?])(?=\s+[A-Z])|$)")
    for m in pattern.finditer(text):
        raw = m.group()
        if not raw or not raw.strip():
            continue
        left = len(raw) - len(raw.lstrip())
        s = raw.strip()
        if s:
            yield s, m.start() + left


class SourceIndex:
    """Documents + sentence units with character spans and line numbers."""

    def __init__(self, input_dir, work_dir):
        self.input_dir = Path(input_dir)
        self.work_dir = Path(work_dir)
        self.docs = []
        self.sentences = []
        self._load()

    def add(self, name, text, kind="text"):
        text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        if not text.strip():
            return
        doc = {"name": name, "kind": kind, "text": text, "chars": len(text)}
        # Page markers from PDF text extraction: \f or --- page N ---
        pages = []
        if "\f" in text:
            parts = text.split("\f")
            pos = 0
            for i, part in enumerate(parts, 1):
                pages.append({"page": i, "start": pos, "end": pos + len(part)})
                pos += len(part) + 1
        else:
            for m in re.finditer(r"(?m)^\s*---\s*page\s+(\d+)\s*---\s*$", text, re.I):
                pages.append({"page": int(m.group(1)), "start": m.start(), "end": m.end()})
        doc["pages"] = pages
        self.docs.append(doc)
        # Sentences: Chinese/English terminal punctuation, preserving offsets.
        for s, s_start in _sentence_units(text):
            if len(s) < 3:
                continue
            line = text.count("\n", 0, s_start) + 1
            page = self._page_for(doc, s_start)
            self.sentences.append({
                "text": s, "doc": name, "kind": kind, "start": s_start,
                "end": s_start + len(s), "line": line, "page": page,
            })

    @staticmethod
    def _page_for(doc, pos):
        for p in doc.get("pages") or []:
            if p["start"] <= pos <= p["end"]:
                return p["page"]
        return None

    def _load(self):
        # 1) Agent-extracted text wins (PDF/OCR tool output).
        extra = self.work_dir / "source_text.txt"
        if extra.exists():
            text = read_text(extra)
            # Split "### FILE name" blocks when present.
            blocks = re.split(r"(?m)^###\s+FILE\s+(.+?)\s*$", text)
            if len(blocks) > 1:
                for i in range(1, len(blocks) - 1, 2):
                    self.add(blocks[i].strip(), blocks[i + 1], "agent_extracted")
            else:
                self.add("source_text.txt", text, "agent_extracted")
        # 2) Native text-like inputs.
        for p in sorted(self.input_dir.rglob("*")):
            if not p.is_file() or p.name in {"case.json", "task.md", "config.json"}:
                continue
            low = p.name.lower()
            if low.startswith("~$"):
                continue
            suffix = p.suffix.lower()
            if suffix in TEXT_EXT:
                self.add(str(p.relative_to(self.input_dir)), read_text(p), suffix.lstrip("."))
            elif suffix == ".pdf":
                self._add_pdf(p)
            elif suffix == ".docx":
                self._add_docx(p)
            elif suffix == ".pptx":
                self._add_pptx(p)

    def _add_pdf(self, p):
        text = ""
        try:
            import subprocess
            r = subprocess.run(["pdftotext", "-layout", str(p), "-"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if r.returncode == 0:
                text = r.stdout.decode("utf-8", "ignore")
        except Exception:
            pass
        if not text:
            # Honest fallback: only printable runs; do not pretend it is full text.
            raw = p.read_bytes()
            chunks = re.findall(rb"[\x20-\x7e\n\r\t]{40,}", raw)
            text = "\n".join(c.decode("latin-1", "ignore") for c in chunks)[:200000]
        self.add(str(p.relative_to(self.input_dir)), text, "pdf")

    def _add_docx(self, p):
        try:
            with zipfile.ZipFile(p) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            text = re.sub(r"</w:p>", "\n", xml)
            text = re.sub(r"<[^>]+>", "", text)
            self.add(str(p.relative_to(self.input_dir)), text, "docx")
        except Exception:
            pass

    def _add_pptx(self, p):
        try:
            with zipfile.ZipFile(p) as z:
                texts = []
                for n in sorted(z.namelist()):
                    if re.match(r"ppt/slides/slide\d+\.xml$", n):
                        xml = z.read(n).decode("utf-8", "ignore")
                        texts.extend(re.findall(r"<a:t>(.*?)</a:t>", xml))
            self.add(str(p.relative_to(self.input_dir)), "\n".join(texts), "pptx")
        except Exception:
            pass

    def quote_for(self, needle, maxlen=220):
        needle = clean_space(needle)
        if not needle:
            return None
        for s in self.sentences:
            if needle in s["text"]:
                return dict(quote=s["text"][:maxlen], doc=s["doc"], start=s["start"],
                            end=s["end"], line=s["line"], page=s["page"])
        # substring fallback on a distinctive fragment
        for s in self.sentences:
            if needle[:8] and needle[:8] in s["text"]:
                return dict(quote=s["text"][:maxlen], doc=s["doc"], start=s["start"],
                            end=s["end"], line=s["line"], page=s["page"])
        return None

    def collect_numbers(self, limit=40):
        out = []
        for s in self.sentences:
            for m in re.finditer(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|mM|μM|uM|nM|ng/mL|μg/mL|mg/mL|"
                                 r"kg|g|mg|µg|nm|µm|um|mm|cm|m|h|min|s|°C|℃|kPa|MPa|V|W|"
                                 r"nmol|pmol|fold|倍|天|周|小时|分钟)?", s["text"]):
                val = float(m.group(1))
                if 1900 <= val <= 2100 and not m.group(2):
                    continue
                out.append({"value": val, "unit": m.group(2) or "", "sentence": s["text"][:180],
                            "doc": s["doc"], "start": s["start"], "line": s["line"]})
                if len(out) >= limit:
                    return out
        return out


def find_values(obj, names, depth=0):
    """All values whose key contains one of names, recursively."""
    out = []
    if depth > 12:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(n in kl for n in names):
                out.append(v)
            out.extend(find_values(v, names, depth + 1))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(find_values(v, names, depth + 1))
    return out


def first_value(case, names):
    vals = find_values(case, names)
    for v in vals:
        if v not in (None, "", [], {}):
            return v
    return None


def _entities_from_value(v):
    out = []
    if isinstance(v, str):
        for part in re.split(r"[,，;；\n]", v):
            if not is_bad_term(part):
                out.append({"name": clean_term(part), "type": infer_type(part), "source": "case field"})
    elif isinstance(v, list):
        for item in v:
            if isinstance(item, str) and not is_bad_term(item):
                out.append({"name": clean_term(item), "type": infer_type(item), "source": "case field"})
            elif isinstance(item, dict):
                nm = item.get("name") or item.get("label") or item.get("term") or item.get("entity")
                if nm and not is_bad_term(nm):
                    out.append({"name": clean_term(nm),
                                "type": str(item.get("type") or infer_type(nm)),
                                "source": "case field"})
    elif isinstance(v, dict):
        for k, val in v.items():
            if not is_bad_term(k):
                out.append({"name": clean_term(k), "type": infer_type(k), "source": "case field"})
    return out


def infer_type(name):
    n = str(name).lower()
    if re.fullmatch(r"[A-Z][A-Z0-9\-]{1,9}", str(name)) and re.search(r"[A-Z]", str(name)):
        return "molecule"
    if any(k in n for k in ["基因", "蛋白", "protein", "receptor", "受体", "kinase", "激酶",
                            "enzyme", "酶", "抗体", "antibody", "ligand", "配体", "mirna", "mrna"]):
        return "molecule"
    if any(k in n for k in ["细胞", "cell", "组织", "tissue", "菌", "strain", "organoid", "类器官"]):
        return "biological"
    if any(k in n for k in ["仪器", "装置", "device", "apparatus", "spectro", "microscope",
                            "色谱", "质谱", "反应器", "reactor", "泵", "pump", "检测器",
                            "transwell", "小室", "培养皿", "离心", "电泳"]):
        return "apparatus"
    if any(k in n for k in ["步骤", "阶段", "phase", "stage", "流程", "route", "合成", "处理"]):
        return "process"
    if any(k in n for k in ["结果", "result", "结论", "outcome", "效应", "phenotype", "表型"]):
        return "outcome"
    return "concept"


def _relation_from_values(v):
    rels = []
    if isinstance(v, list):
        for item in v:
            if isinstance(item, dict):
                a = item.get("from") or item.get("source") or item.get("subject") or item.get("a")
                b = item.get("to") or item.get("target") or item.get("object") or item.get("b")
                typ = item.get("type") or item.get("relation") or item.get("label") or "related_to"
                if a and b:
                    rels.append({"from": clean_term(a), "to": clean_term(b), "type": str(typ),
                                 "source": "case field", "quote": str(item.get("quote") or ""),
                                 "direction_evidence": "case field: " + str(typ)})
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                rels.append({"from": clean_term(item[0]), "to": clean_term(item[1]),
                             "type": "related_to", "source": "case field", "quote": "",
                             "direction_evidence": "case field ordering"})
    return rels


def extract_relations_from_text(src):
    rels = []
    for s in src.sentences:
        text = s["text"]
        # arrows first
        for m in re.finditer(r"([\u4e00-\u9fffA-Za-z0-9\-/]{2,24})\s*(?:→|->|—>)\s*([\u4e00-\u9fffA-Za-z0-9\-/]{2,24})", text):
            a, b = clean_term(m.group(1)), clean_term(m.group(2))
            if not is_bad_term(a) and not is_bad_term(b):
                rels.append(_rel(a, b, "leads_to", s, "arrow in source"))
        # Chinese verb pattern
        verbs = "|".join(re.escape(v) for v, _ in sorted(CN_VERBS, key=lambda x: -len(x[0])))
        for m in re.finditer(r"([\u4e00-\u9fffA-Za-z0-9\-/ ]{2,40}?)\s*(%s)\s*([\u4e00-\u9fffA-Za-z0-9\-/ ]{2,40})" % verbs, text):
            a, v, b = clean_term(m.group(1)), m.group(2), clean_term(m.group(3))
            if is_bad_term(a) or is_bad_term(b):
                continue
            rels.append(_rel(a, b, VERB_MAP.get(v, v), s, "verb in source: " + v))
        # English verb pattern
        everbs = "|".join(re.escape(v) for v, _ in sorted(EN_VERBS, key=lambda x: -len(x[0])))
        for m in re.finditer(r"\b([A-Z][A-Za-z0-9\-]{1,18})\s+(%s)\s+([A-Z][A-Za-z0-9\-]{1,18})\b" % everbs, text):
            a, v, b = clean_term(m.group(1)), m.group(2).lower(), clean_term(m.group(3))
            rels.append(_rel(a, b, VERB_MAP.get(v, v), s, "verb in source: " + v))
    # numbered steps -> process order (honest, no causal claim)
    steps = []
    for s in src.sentences:
        m = re.match(r"^\s*(?:step\s*)?(\d{1,2})[.)、]\s*(.{4,120})$", s["text"], re.I)
        if m:
            steps.append((int(m.group(1)), clean_term(m.group(2), 60), s))
    steps.sort()
    for (_, a, sa), (_, b, sb) in zip(steps, steps[1:]):
        if a and b and a != b:
            rels.append(_rel(a, b, "next_step", sa, "numbered step order"))
    # de-duplicate, keep first quote
    seen, out = set(), []
    for r in rels:
        key = (r["from"].lower(), r["to"].lower(), r["type"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out[:24]


def _rel(a, b, typ, sent, direction):
    return {"from": a, "to": b, "type": typ, "source": sent["doc"],
            "quote": sent["text"][:220], "span": [sent["start"], sent["end"]],
            "line": sent["line"], "page": sent.get("page"),
            "direction_evidence": direction}


def extract_data(case, src):
    """Return {'series': [{name, unit, points:[{label,value,unit,quote,...}]}], 'flat': [...]}"""
    series = []
    # explicit series / chart data
    raw = first_value(case, ["series", "chart_data", "chartdata", "datasets", "measurements"])
    if raw:
        series.extend(_series_from_value(raw))
    # CSV/TSV files
    for p in sorted(src.input_dir.rglob("*")):
        if p.suffix.lower() in {".csv", ".tsv"} and p.is_file():
            text = read_text(p)
            series.extend(_series_from_table(text, p.name, "\t" if p.suffix.lower() == ".tsv" else ","))
    # Markdown pipe tables
    for doc in src.docs:
        if doc["kind"] in {"md", "markdown", "txt"}:
            series.extend(_series_from_markdown(doc["text"], doc["name"]))
    # Explicit simple data list
    raw2 = first_value(case, ["data", "values", "numeric", "table"])
    if raw2:
        flat = _flat_from_value(raw2)
        if flat:
            series.append({"name": "source values", "unit": flat[0].get("unit", ""), "points": flat})
    # Text numeric fallback only when nothing structured was found.
    if not series:
        pts = []
        unit_pat = (r"(%|mM|μM|uM|nM|ng/mL|μg/mL|mg/mL|kg|g|mg|µg|nm|µm|um|mm|cm|"
                    r"h|min|s|°C|℃|kPa|MPa|V|W|nmol|pmol|fold|倍)?")
        patterns = [
            r"(?:^|[，,；;。.\n])\s*([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9 /%\-]{0,28}?)\s*"
            r"(?:was|were|is|are|of|为|是|[:：=])\s*(\d+(?:\.\d+)?)\s*" + unit_pat,
            r"(?:^|[，,；;。.\n])\s*([\u4e00-\u9fff][\u4e00-\u9fffA-Za-z /%\-]{0,22}?)\s*"
            r"(\d+(?:\.\d+)?)\s*" + unit_pat,
            r"(?:^|(?<=[\s,;.]))([A-Za-z\u4e00-\u9fff][\u4e00-\u9fffA-Za-z0-9 /%\-]{0,30}?)\s+"
            r"(?:by|to|versus|vs\.?|compared with|达到|降至|升高至)\s+"
            r"(\d+(?:\.\d+)?)\s*" + unit_pat,
        ]
        for s in src.sentences:
            for pat in patterns:
                for m in re.finditer(pat, s["text"]):
                    label = clean_term(m.group(1), 30)
                    label = re.split(r"\b(?:increased|decreased|reduced|enhanced|improved|"
                                     r"promoted|inhibited)\b", label, flags=re.I)[-1].strip()
                    label = re.sub(r"^(?:inhibition|activation|knockdown|overexpression)\s+of\s+", "",
                                   label, flags=re.I).strip()
                    if is_bad_term(label) or re.search(r"\b(?:by|to|at|for|with|from)$", label, re.I):
                        continue
                    pts.append({"label": label, "value": float(m.group(2)), "unit": m.group(3) or "",
                                "quote": s["text"][:180], "doc": s["doc"], "start": s["start"],
                                "line": s["line"], "page": s.get("page")})
                    if len(pts) >= 12:
                        break
                if len(pts) >= 12:
                    break
            if len(pts) >= 12:
                break
        if pts:
            series.append({"name": "source values", "unit": pts[0].get("unit", ""), "points": pts})
    # Normalize and cap
    clean_series = []
    for i, s in enumerate(series[:6]):
        pts = [p for p in s.get("points", []) if isinstance(p.get("value"), (int, float))][:14]
        if pts:
            clean_series.append({"name": clean_space(s.get("name") or "series %d" % (i + 1))[:40],
                                 "unit": clean_space(s.get("unit") or pts[0].get("unit") or ""),
                                 "points": pts})
    flat = []
    for s in clean_series:
        for p in s["points"]:
            q = dict(p)
            q["series"] = s["name"]
            q["unit"] = p.get("unit") or s["unit"]
            flat.append(q)
    return {"series": clean_series, "flat": flat[:40]}


def _series_from_value(v):
    out = []
    if isinstance(v, dict):
        # {series: [...]} or {label: value}
        for key in ("series", "items", "data"):
            if key in v and isinstance(v[key], list):
                return _series_from_value(v[key])
        pts = []
        for k, val in v.items():
            if isinstance(val, (int, float)):
                pts.append({"label": str(k), "value": float(val), "unit": "", "quote": "", "doc": "case field"})
            elif isinstance(val, dict) and isinstance(val.get("value"), (int, float)):
                pts.append({"label": str(val.get("label") or k), "value": float(val["value"]),
                            "unit": str(val.get("unit") or ""), "quote": str(val.get("quote") or ""),
                            "doc": "case field"})
        if pts:
            out.append({"name": str(v.get("name") or "source values"), "unit": str(v.get("unit") or ""), "points": pts})
    elif isinstance(v, list):
        # list of dicts, or list of {name, points}
        if v and isinstance(v[0], dict) and "points" in v[0]:
            for s in v:
                pts = _flat_from_value(s.get("points"))
                if pts:
                    out.append({"name": str(s.get("name") or "series"), "unit": str(s.get("unit") or ""), "points": pts})
        else:
            pts = _flat_from_value(v)
            if pts:
                out.append({"name": "source values", "unit": pts[0].get("unit", ""), "points": pts})
    return out


def _flat_from_value(v):
    pts = []
    if isinstance(v, list):
        for item in v:
            if isinstance(item, dict):
                lab = item.get("label") or item.get("name") or item.get("category") or item.get("x")
                val = item.get("value") if "value" in item else item.get("y")
                try:
                    val = float(val)
                except Exception:
                    continue
                pts.append({"label": clean_space(lab or "value")[:32], "value": val,
                            "unit": str(item.get("unit") or ""), "quote": str(item.get("quote") or ""),
                            "doc": str(item.get("source") or "case field"), "start": None, "line": None})
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                try:
                    val = float(item[1])
                except Exception:
                    continue
                pts.append({"label": clean_space(item[0])[:32], "value": val, "unit": "",
                            "quote": "", "doc": "case field", "start": None, "line": None})
    return pts


def _series_from_table(text, name, delimiter):
    out = []
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except Exception:
        return out
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if len(rows) < 2:
        return out
    header = [clean_space(c) for c in rows[0]]
    num_cols = []
    for j in range(1, len(header)):
        vals = []
        for r in rows[1:8]:
            if j < len(r):
                try:
                    vals.append(float(str(r[j]).strip().replace(",", "")))
                except Exception:
                    pass
        if len(vals) >= max(1, min(3, len(rows) - 1)):
            num_cols.append(j)
    if not num_cols:
        return out
    for j in num_cols:
        unit = ""
        m = re.search(r"\(([^)]+)\)|\[([^\]]+)\]", header[j])
        if m:
            unit = m.group(1) or m.group(2)
        pts = []
        for r in rows[1:]:
            if j >= len(r) or not r[0].strip():
                continue
            try:
                val = float(str(r[j]).strip().replace(",", ""))
            except Exception:
                continue
            pts.append({"label": clean_space(r[0])[:32], "value": val, "unit": unit,
                        "quote": delimiter.join(r)[:180], "doc": name,
                        "start": None, "line": None})
        if pts:
            out.append({"name": header[j] or "series", "unit": unit, "points": pts})
    return out


def _series_from_markdown(text, name):
    out = []
    lines = text.splitlines()
    i = 0
    while i < len(lines) - 1:
        if "|" not in lines[i] or not re.match(r"^\s*\|?[\s:|-]+\|", lines[i + 1]):
            i += 1
            continue
        block = []
        j = i
        while j < len(lines) and "|" in lines[j]:
            block.append(lines[j])
            j += 1
        rows = [[clean_space(c) for c in ln.strip().strip("|").split("|")] for ln in block]
        if len(rows) >= 3:
            synth = "\n".join(",".join(r) for r in [rows[0]] + rows[2:])
            out.extend(_series_from_table(synth, name, ","))
        i = max(j, i + 1)
    return out


def parse_sections(src):
    """Very small IMRaD/Chinese-section parser; preserves sentence anchors."""
    heads = {
        "abstract": r"^(abstract|summary|摘要)$",
        "introduction": r"^(introduction|background|引言|背景)$",
        "methods": r"^(methods?|materials?\s+and\s+methods?|方法|材料与方法|实验方法)$",
        "results": r"^(results?|findings?|结果)$",
        "discussion": r"^(discussion|讨论)$",
        "conclusion": r"^(conclusions?|结论|总结)$",
    }
    sections = {k: [] for k in heads}
    current = None
    for doc in src.docs:
        current = None
        for line in doc["text"].splitlines():
            t = clean_space(line).strip("#* ").strip()
            matched = None
            for key, pat in heads.items():
                if re.match(pat, t, re.I) and len(t) <= 40:
                    matched = key
                    break
            if matched:
                current = matched
                continue
            if current:
                sections[current].append(t)
    # If no headings, use the whole text as results-ish material.
    if not any(sections.values()):
        all_text = [s["text"] for s in src.sentences]
        sections["results"] = all_text
    return {k: [x for x in v if x] for k, v in sections.items()}


def _sentences_in(section_text, src, limit=12):
    blob = "\n".join(section_text)
    out = []
    for s in src.sentences:
        if s["text"] and s["text"] in blob and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _short_claim(s, maxlen=110):
    s = clean_space(s)
    s = re.sub(r"^(此外|同时|然而|因此|结果表明|结果显示|我们发现|我们认为)[，,]\s*", "", s)
    if len(s) > maxlen:
        cut = re.split(r"[，,；;]", s)
        acc = ""
        for part in cut:
            if len(acc) + len(part) + 1 > maxlen:
                break
            acc = (acc + "，" + part) if acc else part
        s = acc or s[:maxlen]
    return s


def _fit_slides(slides, n):
    if len(slides) <= n:
        return slides
    priority = ["title", "question", "gap", "approach", "result", "result",
                "implication", "limitation", "result", "backup"]
    chosen, used = [], set()
    for arc in priority:
        for i, s in enumerate(slides):
            if i in used:
                continue
            if s.get("arc") == arc:
                chosen.append((i, s))
                used.add(i)
                break
        if len(chosen) >= n:
            break
    if len(chosen) < n:
        for i, s in enumerate(slides):
            if i not in used:
                chosen.append((i, s))
            if len(chosen) >= n:
                break
    chosen.sort(key=lambda x: x[0])
    return [s for _, s in chosen[:n]]


def make_slides(facts, src, case):
    """Build a one-claim-per-slide deck, with page-level evidence anchors."""
    spec_slides = facts.get("spec_slides") or []
    sections = parse_sections(src)
    n = first_value(case, ["slide_count", "max_slides", "num_slides", "page_limit", "slides_count"])
    try:
        n = int(n)
    except Exception:
        n = 8
    n = max(5, min(n, 16))
    title = facts.get("title") or "学术汇报"
    slides = []

    def add(title_, claim, bullets, evidence, note, arc="evidence"):
        slides.append({"title": title_[:70], "claim": claim[:120],
                       "bullets": [b[:90] for b in bullets][:4],
                       "evidence": evidence, "note": note[:220], "arc": arc,
                       "time_sec": None})

    # 1 title
    add(title, "本次汇报的主线与证据范围", ["材料：来源论文 / 数据 / 图稿", "原则：每页一个主张，逐页可回溯"],
        {"section": "title", "quote": title, "doc": "case.json", "span": None,
         "line": 1, "figure_refs": []},
        "开场 20 秒：说明问题、材料与汇报边界。", "title")

    # 2 question
    q = (sections.get("abstract") or sections.get("introduction") or [])[:2]
    q_text = q[0] if q else "来源未给出明确研究问题"
    add("研究问题", _short_claim(q_text),
        [x for x in q[1:3]] or ["来源未报告更多背景"],
        _ev(q_text, src, "abstract/introduction"), "先让听众知道要解决什么，不展开方法。", "question")

    # 3 gap
    gap_sents = [s for s in src.sentences if re.search(r"however|unknown|remain|unclear|缺乏|尚不清|未知|有待|limitation", s["text"], re.I)]
    gap = gap_sents[0]["text"] if gap_sents else "来源未明确陈述研究缺口"
    add("研究缺口", _short_claim(gap), ["缺口必须由来源明说，不能替作者补写"],
        _ev(gap, src, "introduction/discussion"), "把缺口讲成一句话；没有就诚实说未报告。", "gap")

    # 4 approach
    meth = (sections.get("methods") or [])[:3]
    mtext = meth[0] if meth else "来源未报告方法细节"
    add("方法与技术路线", _short_claim(mtext),
        [x for x in meth[1:3]] or ["方法细节见来源对应章节"],
        _ev(mtext, src, "methods"), "讲清输入、关键步骤与输出，不替作者补参数。", "approach")

    # 5-7 results
    res = _sentences_in(sections.get("results") or sections.get("discussion") or [], src, 20)
    picked = []
    for s in res:
        if re.search(r"\d", s["text"]) or re.search(r"(fig|table|图|表)\s*\d", s["text"], re.I):
            picked.append(s)
    if not picked:
        picked = res[:3]
    for k in range(min(3, len(picked))):
        s = picked[k]
        add("结果 %d" % (k + 1), _short_claim(s["text"]),
            _bullets_from_sentence(s["text"]),
            _ev(s["text"], src, "results", s), "只讲这一条证据；图号/数值与来源逐字对齐。", "result")

    # 8 discussion/implication
    disc = (sections.get("discussion") or sections.get("conclusion") or [])[-2:]
    dtext = disc[-1] if disc else "来源未报告讨论或结论"
    add("讨论与意义", _short_claim(dtext),
        _bullets_from_sentence(dtext), _ev(dtext, src, "discussion/conclusion"),
        "把结论限定在来源证据范围内，区分相关与因果。", "implication")

    # 9 limitations
    lim = [s for s in src.sentences if re.search(r"limitation|future|further|尚需|局限|未来|有待", s["text"], re.I)]
    ltext = lim[0]["text"] if lim else "来源未报告明确局限"
    add("局限与下一步", _short_claim(ltext),
        ["未报告项列入 uncertainty，不在页面上补造"],
        _ev(ltext, src, "discussion"), "主动说明边界，比隐藏局限更可信。", "limitation")

    # 10 backup
    add("备份：来源索引", "每个关键元素都能回到原文",
        ["%s · %s" % (e["name"], (e.get("quote") or e.get("source") or "")[:50]) for e in facts.get("entities", [])[:4]]
        or ["来源未提供实体清单"],
        {"section": "appendix", "quote": "", "doc": "", "span": None, "figure_refs": []},
        "答辩备用，不主动讲。", "backup")

    # Merge agent-provided slides first if present.
    if spec_slides:
        merged = []
        for s in spec_slides:
            ev = s.get("evidence") if isinstance(s.get("evidence"), dict) else {
                "section": str(s.get("evidence") or "agent spec"), "quote": "", "doc": "", "span": None, "figure_refs": []}
            merged.append({"title": str(s.get("title") or "未命名页")[:70],
                           "claim": str(s.get("claim") or (s.get("bullets") or [""])[0])[:120],
                           "bullets": [str(x)[:90] for x in (s.get("bullets") or [])][:4],
                           "evidence": ev, "note": str(s.get("note") or "")[:220],
                           "arc": str(s.get("arc") or "evidence"), "time_sec": s.get("time_sec")})
        slides = merged + slides[len(merged):]
    # Fit requested count by narrative priority, preserving original order.
    slides = _fit_slides(slides, n)
    # Time allocation
    total = first_value(case, ["time_limit", "duration_min", "minutes", "talk_minutes"])
    try:
        total_sec = float(total) * 60 if float(total) < 100 else float(total)
    except Exception:
        total_sec = 600.0
    per = round(total_sec / max(1, len(slides)))
    for s in slides:
        s["time_sec"] = s.get("time_sec") or per
    facts["slides"] = slides
    facts["paper_sections"] = {k: len(v) for k, v in sections.items()}
    return slides


def _bullets_from_sentence(text, maxn=3):
    parts = [clean_space(x) for x in re.split(r"[；;。]|(?<=[a-z])\.\s+", text) if clean_space(x)]
    out = []
    for p in parts:
        if len(p) < 8:
            continue
        out.append(p[:88])
        if len(out) >= maxn:
            break
    return out or [text[:88]]


def _ev(text, src, section, sent=None):
    sent = sent or (src.sentences[0] if src.sentences else None)
    q = src.quote_for(text) if text else None
    refs = re.findall(r"(Fig(?:ure)?\.?\s*\d+[A-Za-z]?|Table\s*\d+|图\s*\d+|表\s*\d+)", text or "", re.I)
    return {"section": section, "quote": (q or {}).get("quote") or (text or "")[:180],
            "doc": (q or {}).get("doc") or (sent or {}).get("doc", ""),
            "span": [(q or {}).get("start"), (q or {}).get("end")] if q else None,
            "line": (q or {}).get("line"), "page": (q or {}).get("page"),
            "figure_refs": refs[:4]}


def _entities_from_text(src):
    """Heuristic scientific entity candidates with a verbatim sentence anchor."""
    out = []
    seen = set()
    generic = {"we", "our", "fig", "figure", "table", "migration", "rate", "cell", "cells",
               "inhibition", "activation", "treatment", "control", "controls", "data",
               "however", "these", "this", "that", "results", "methods", "abstract",
               "introduction", "discussion", "conclusion", "materials", "assay", "assays"}
    for s in src.sentences:
        text = s["text"]
        cands = []
        # Latin gene/protein/acronym-like tokens.
        for m in re.finditer(r"\b([A-Z][A-Za-z0-9\-]{1,15})\b", text):
            tok = m.group(1)
            if tok.lower() in STOP_TERMS or tok.lower() in generic:
                continue
            if len(tok) < 2:
                continue
            cands.append(tok)
        # Chinese noun phrases with a scientific head noun.
        for m in re.finditer(r"([\u4e00-\u9fff]{2,14}(?:蛋白|受体|通路|细胞|基因|表达|迁移|"
                             r"活性|组织|样本|装置|模块|信号|抗体|酶|配体|抑制剂))", text):
            cands.append(m.group(1))
        for cand in cands:
            c = clean_term(cand)
            if is_bad_term(c) or c.lower() in seen:
                continue
            seen.add(c.lower())
            out.append({"name": c, "type": infer_type(c), "source": s["doc"],
                        "quote": text[:220], "span": [s["start"], s["end"]],
                        "line": s["line"], "page": s.get("page")})
            if len(out) >= 12:
                return out
    return out


def extract_facts(case, task_text, src):
    facts = {"title": "", "entities": [], "relations": [], "data": {"series": [], "flat": []},
             "spec_slides": [], "extractive": True, "source_chars": sum(d["chars"] for d in src.docs)}
    # Title
    t = first_value(case, ["title", "topic", "subject", "name"])
    if t:
        facts["title"] = clean_space(t)[:100]
    if not facts["title"] and task_text:
        facts["title"] = clean_space(task_text.splitlines()[0].lstrip("# "))[:100]
    if not facts["title"]:
        facts["title"] = "来源材料汇报"

    # Entities
    ents = []
    for v in find_values(case, ["entities", "nodes", "concepts", "terms", "proteins", "genes", "molecules"]):
        ents.extend(_entities_from_value(v))
    # Quoted terms and relation-derived candidates from source text
    if not ents:
        ents = _entities_from_text(src)
    # Relations (also seeds entities)
    rels = []
    for v in find_values(case, ["relations", "edges", "links", "interactions", "pathway", "steps"]):
        rels.extend(_relation_from_values(v))
    if not rels:
        rels = extract_relations_from_text(src)
    for r in rels:
        for name in (r["from"], r["to"]):
            if not is_bad_term(name):
                ents.append({"name": name, "type": infer_type(name), "source": r.get("source", ""),
                             "quote": r.get("quote", ""), "span": r.get("span"),
                             "line": r.get("line"), "page": r.get("page")})
    # Bullet / heading fallback
    if not ents:
        for s in src.sentences[:80]:
            t = clean_space(s["text"])
            if 2 <= len(t) <= 34 and not re.search(r"[。！？!?；;]", t) and not is_bad_term(t):
                ents.append({"name": clean_term(t), "type": infer_type(t), "source": s["doc"],
                             "quote": t, "span": [s["start"], s["end"]], "line": s["line"]})
    # Deduplicate and cap
    seen, unique = {}, []
    for e in ents:
        key = e["name"].lower()
        if key in seen or is_bad_term(e["name"]):
            continue
        # Collapse containment duplicates, keeping the shorter canonical name.
        dup = None
        for k, existing in list(seen.items()) if isinstance(seen, dict) else []:
            if key in k or k in key:
                dup = existing
                break
        if dup:
            if len(key) < len(dup["name"].lower()):
                unique = [x for x in unique if x is not dup]
                seen.pop(dup["name"].lower(), None)
            else:
                continue
        seen[key] = e
        if not e.get("quote"):
            q = src.quote_for(e["name"])
            if q:
                e.update({"quote": q["quote"], "span": [q["start"], q["end"]],
                          "line": q["line"], "page": q["page"], "source": q["doc"]})
            elif e.get("source") in {"case field", "agent spec"}:
                e.update({"quote": "case field: " + e["name"], "source": "case.json", "line": 1})
        unique.append(e)
        if len(unique) >= 14:
            break
    if not unique:
        unique = [{"name": "来源材料", "type": "concept", "source": "not_reported",
                   "quote": "", "span": None, "line": None}]
    for i, e in enumerate(unique, 1):
        e["id"] = "E%d" % i
    facts["entities"] = unique
    # Keep only relations whose endpoints resolve
    names = {e["name"].lower(): e["name"] for e in unique}
    clean_rels = []
    for r in rels:
        a = _resolve_name(r["from"], names)
        b = _resolve_name(r["to"], names)
        if a and b and a != b:
            r = dict(r, **{"from": a, "to": b})
            if not r.get("quote") and r.get("source") in {"case field", "agent spec"}:
                r.update({"quote": "case field: %s -> %s" % (a, b), "source": "case.json",
                          "line": 1, "direction_evidence": r.get("direction_evidence") or r.get("type", "")})
            clean_rels.append(r)
    facts["relations"] = clean_rels[:24]
    # Data
    facts["data"] = extract_data(case, src)
    # Agent spec merged later by core
    facts["extractive"] = not (find_values(case, ["entities", "relations"]) or
                               (src.work_dir / "spec.json").exists())
    return facts


def _resolve_name(raw, names):
    """Resolve a relation endpoint to the shortest known entity it contains."""
    raw_l = clean_term(raw).lower()
    candidates = [v for k, v in names.items() if k and (k in raw_l or raw_l in k)]
    if candidates:
        return sorted(candidates, key=len)[0]
    return names.get(raw_l)


def merge_spec(facts, spec, src):
    if not isinstance(spec, dict):
        return facts
    out = dict(facts)
    if spec.get("title"):
        out["title"] = clean_space(spec["title"])[:100]
    ents = []
    if isinstance(spec.get("entities"), list):
        for e in spec["entities"]:
            if isinstance(e, str) and not is_bad_term(e):
                ents.append({"name": clean_term(e), "type": infer_type(e), "source": "agent spec",
                             "quote": "", "span": None})
            elif isinstance(e, dict) and (e.get("name") or e.get("label")):
                nm = clean_term(e.get("name") or e.get("label"))
                if not is_bad_term(nm):
                    q = src.quote_for(str(e.get("quote") or nm))
                    ents.append({"name": nm, "type": str(e.get("type") or infer_type(nm)),
                                 "source": str(e.get("source") or "agent spec"),
                                 "quote": str(e.get("quote") or (q or {}).get("quote") or ""),
                                 "span": [q["start"], q["end"]] if q else e.get("span"),
                                 "line": (q or {}).get("line"), "page": (q or {}).get("page")})
    if ents:
        for i, e in enumerate(ents[:16], 1):
            e["id"] = "E%d" % i
        out["entities"] = ents[:16]
        out["extractive"] = False
    rels = []
    if isinstance(spec.get("relations"), list):
        for r in spec["relations"]:
            if isinstance(r, dict) and r.get("from") and r.get("to"):
                q = src.quote_for(str(r.get("quote") or r.get("from")))
                rels.append({"from": clean_term(r["from"]), "to": clean_term(r["to"]),
                             "type": str(r.get("type") or "related_to"),
                             "source": str(r.get("source") or "agent spec"),
                             "quote": str(r.get("quote") or (q or {}).get("quote") or ""),
                             "span": [q["start"], q["end"]] if q else r.get("span"),
                             "direction_evidence": str(r.get("direction_evidence") or r.get("type") or "agent spec")})
            elif isinstance(r, (list, tuple)) and len(r) >= 2:
                rels.append({"from": clean_term(r[0]), "to": clean_term(r[1]), "type": "related_to",
                             "source": "agent spec", "quote": "", "direction_evidence": "agent spec ordering"})
    if rels:
        out["relations"] = rels[:30]
    # Data override
    if isinstance(spec.get("data"), list) and spec["data"]:
        pts = _flat_from_value(spec["data"])
        if pts:
            out["data"] = {"series": [{"name": "agent spec", "unit": pts[0].get("unit", ""), "points": pts}],
                           "flat": pts}
    if isinstance(spec.get("slides"), list):
        out["spec_slides"] = spec["slides"]
    for k in ("slide_count", "audience", "time_limit", "template_notes", "layout"):
        if spec.get(k) is not None:
            out[k] = spec[k]
    return out
