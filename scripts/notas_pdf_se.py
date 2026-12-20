"""Archiva únicamente versiones públicas vigentes. El Word sigue siendo la fuente."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from nombres_se import version


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def valid_pdf(path):
    if not path.is_file() or path.is_symlink():
        return False
    result = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True)
    return result.returncode == 0 and bool(re.search(r"^Pages:\s+[12]\s*$", result.stdout, re.M))


def build(root):
    data = root / "data"
    payload = json.loads((data/"indicadores.json").read_bytes())
    catalog = data / "notas_se.json"
    folder = root / "downloads/historial-se"
    folder.mkdir(exist_ok=True, parents=True)
    entries = json.loads(catalog.read_bytes())["ediciones"] if catalog.exists() else []
    latest = {}
    for record in entries:
        latest[record["clave"]] = record
    known = {r["pdf"]:r["huella_pdf"] for r in entries}
    pending = []
    for key, ind in payload["indicators"].items():
        note = ind.get("nota") or {}
        path = f"downloads/indicadores/{key}/nota/{key}_nota.docx"
        if not (re.fullmatch("[A-Z0-9_]+",key) and note.get("available") and note.get("status")=="vigente"
                and note.get("periodo") and path == note.get("path") == ind.get("url_nota_individual")):
            continue
        word = root/path
        if word.is_symlink() or not word.is_file():
            continue
        name = f"SE_{key}_{version(word,full=True)}.pdf"
        target = folder/name
        relative = target.relative_to(root).as_posix()
        if relative in known and target.is_file() and digest(target)==known[relative]:
            target_ok = True
        else:
            target_ok = False
        pending.append((key,word,target,target_ok))
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        sources = [str(word) for _,word,_,ok in pending if not ok]
        if sources:
            subprocess.run(["soffice", "-env:UserInstallation="+(tmp/"profile").as_uri(), "--headless",
                            "--convert-to", "pdf", "--outdir",temp,*sources], check=True, timeout=220)
        current = {}
        for key, word, target, ok in pending:
            ind = payload["indicators"][key]
            note = ind["nota"]
            if not ok:
                result = tmp/(word.stem+".pdf")
                if not valid_pdf(result):
                    print("::warning::Sin PDF válido de una o dos páginas para "+key)
                    continue
                shutil.copyfile(result,target)
            relative = target.relative_to(root).as_posix()
            if relative in known and digest(target)!=known[relative]:
                raise ValueError("La huella del archivo histórico no coincide")
            # La serie puede incluir fechas futuras que el Word aún no muestra.
            period = note.get("observed_through") if key == "TASA" else None
            record = dict(clave=key,periodo=period or note["periodo"],publicacion=ind.get("fecha_publicacion_oficial"),
                          edicion=payload["meta"]["generated_at"],pdf=relative,huella_pdf=digest(target),
                          fuente=ind.get("url_boletin_oficial"),huella_fuente=note.get("source_sha256"))
            previous = latest.get(key,{})
            if any(record[k]!=previous.get(k) for k in ("pdf","periodo","publicacion","huella_fuente")):
                entries.append(record)
            current[key] = relative
    catalog.write_text(json.dumps(dict(corte=payload["meta"]["generated_at"],vigentes=current,ediciones=entries),ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"{len(current)} notas PDF vigentes, {len(entries)} ediciones")


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[1])
