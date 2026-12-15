"""Local experimental frame generation API; never enabled in multi-account mode."""
import os
import math
import shutil
import subprocess
import tempfile
import threading
import zipfile
import io
from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from . import accounts
from .paths import ROOT

router = APIRouter()
lock = threading.Lock()
FIELDS = {"a":(52,40,65),"b":(40,25,55),"dbl":(18,12,26),
          "rim":(3.5,2.5,6),"depth":(4.5,3,7),"groove":(0.65,0.2,1),
          "groove-height":(1.5,0.6,2.5),"bridge-height":(5,3,8),
          "bridge-y":(8,-10,14),"sag":(2,0,5),"base":(4,-1,10),"face-form":(0,0,20),"shape":(3,2,4),
          "rounding":(0.45,0,0.8),"lug":(3,0,6),"lug-y":(0,-22,22),"lug-height":(6,3,10),"style":(0,0,6),"bridge-arch":(1.5,0,4),"variable-rim":(0,0,1),"rim-top":(4,2,6),"rim-bottom":(2.5,2,6),"rim-nasal":(3,2,6),"rim-temporal":(4.5,2,6),"pads":(0,0,1),"pad-height":(12,6,18),"pad-width":(4,2,6),"pad-depth":(3,1,5),"pad-y":(-3,-15,10),"pad-angle":(12,-25,25),"pad-round":(0.8,0,1)}

def local(request):
    if accounts.MULTI or not request.client or request.client.host not in ("127.0.0.1","::1"):
        raise HTTPException(403,"Designer disponível apenas localmente.")
    if request.headers.get("sec-fetch-site") not in (None,"same-origin","none"):
        raise HTTPException(403,"Origem não permitida.")

def blender():
    custom=os.environ.get("SURFACELAB_BLENDER")
    if custom and Path(custom).is_file(): return custom
    exe=shutil.which("blender")
    if exe: return exe
    base=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Blender Foundation"
    paths=sorted(base.glob("Blender */blender.exe"),reverse=True)
    return str(paths[0]) if paths else None

@router.get("/api/frame/status")
def status(request:Request):
    local(request)
    return {"available":bool(blender()),"fields":FIELDS}

@router.post("/api/frame/generate")
def generate(request:Request, values:dict):
    local(request)
    exe=blender()
    if not exe: raise HTTPException(503,"Blender não encontrado.")
    if set(values)-set(FIELDS): raise HTTPException(400,"Parâmetro desconhecido.")
    args=[]
    for k,(default,lo,hi) in FIELDS.items():
        v=values.get(k,default)
        if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or not lo<=v<=hi:
            raise HTTPException(400,f"Valor inválido: {k}")
        args.extend(["--"+k,str(v)])
    if not lock.acquire(blocking=False): raise HTTPException(409,"Já existe uma geração em andamento.")
    try:
        with tempfile.TemporaryDirectory(prefix="surfacelab-") as tmp:
            cmd=[exe,"--background","--factory-startup","--python-exit-code","1","--python",
                 str(ROOT/"frame_designer"/"generate_front.py"),"--","--output",tmp,*args]
            try:
                result=subprocess.run(cmd,capture_output=True,timeout=120,encoding="utf-8",errors="replace")
            except subprocess.TimeoutExpired:
                raise HTTPException(504,"Blender excedeu o limite de execução.")
            except OSError:
                raise HTTPException(503,"Não foi possível executar o Blender.")
            stl=Path(tmp)/"SurfaceLab_frente.stl"
            blend=Path(tmp)/"SurfaceLab_frente.blend"
            if result.returncode or not stl.is_file() or not blend.is_file():
                log=result.stderr+"\n"+result.stdout
                errors=[line.strip() for line in log.splitlines() if line.strip().startswith(("ValueError:", "RuntimeError:"))]
                detail=errors[-1].split(":",1)[1].strip() if errors else "Não foi possível gerar a geometria no Blender. Revise os parâmetros."
                raise HTTPException(422,detail)
            # Return both files as one response; no arbitrary file access or persistent server files.
            import base64
            return {"stl":base64.b64encode(stl.read_bytes()).decode("ascii"),
                    "blend":base64.b64encode(blend.read_bytes()).decode("ascii")}
    finally:
        lock.release()
