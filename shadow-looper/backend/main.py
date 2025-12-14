import os
import re
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import yt_dlp

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class VideoRequest(BaseModel):
    url: str

def parse_vtt(file_path):
    """
    Lê um arquivo .vtt (legenda) e transforma em uma lista de objetos JSON.
    Formato: [{ "start": 10.5, "end": 12.0, "text": "Hello world" }]
    """
    segments = []
    
    # Regex para encontrar tempos no formato 00:00:00.000
    time_pattern = re.compile(r"(\d{2}:\d{2}:\d{2}\.\d{3}) --> (\d{2}:\d{2}:\d{2}\.\d{3})")
    
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        
        current_start = None
        current_end = None
        current_text = []
        
        for line in lines:
            line = line.strip()
            
            # Se encontrar o timestamp
            time_match = time_pattern.search(line)
            if time_match:
                # Salva o segmento anterior se existir
                if current_start is not None and current_text:
                    segments.append({
                        "start": time_str_to_seconds(current_start),
                        "end": time_str_to_seconds(current_end),
                        "text": " ".join(current_text).strip()
                    })
                    current_text = [] # Reseta texto
                
                current_start = time_match.group(1)
                current_end = time_match.group(2)
            
            # Se não for timestamp, nem cabeçalho, nem vazio, é texto
            elif line and "WEBVTT" not in line and "-->" not in line:
                # Remove tags de estilo como <c> ou <00:00:00>
                clean_text = re.sub(r"<[^>]+>", "", line)
                if clean_text:
                    current_text.append(clean_text)
        
        # Adiciona o último segmento
        if current_start is not None and current_text:
             segments.append({
                "start": time_str_to_seconds(current_start),
                "end": time_str_to_seconds(current_end),
                "text": " ".join(current_text).strip()
            })
            
    except Exception as e:
        print(f"Erro ao processar VTT: {e}")
        
    return segments

def time_str_to_seconds(time_str):
    """Converte '00:01:02.500' para segundos (float)"""
    h, m, s = time_str.split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)

@app.post("/api/process-video")
def process_video(request: VideoRequest):
    print(f"Processando: {request.url}")
    
    # Nome base para salvar arquivos temporários
    output_template = "temp_video"
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'quiet': True,
        'no_warnings': True,
        'cookiefile': 'cookies.txt',
        
        # Configurações de Legenda
        'writesubtitles': True,      # Baixar legendas manuais
        'writeautomaticsub': True,   # Baixar legendas auto-geradas (se não houver manual)
        'subtitleslangs': ['en'],    # Preferência por Inglês (pode mudar para ['en', 'pt'])
        'skip_download': True,       # Não baixar o vídeo real, só info e legendas
        'outtmpl': output_template,  # Nome do arquivo
    }

    try:
        # 1. Extrair info e baixar legenda
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(request.url, download=True) # download=True aqui baixa a LEGENDA, não o video (pq skip_download=True)
            
            # 2. Encontrar qual arquivo de legenda foi baixado
            # O yt-dlp salva como temp_video.en.vtt ou temp_video.pt.vtt
            vtt_filename = None
            for file in os.listdir("."):
                if file.startswith("temp_video") and file.endswith(".vtt"):
                    vtt_filename = file
                    break
            
            subtitles_data = []
            if vtt_filename:
                print(f"Legenda encontrada: {vtt_filename}")
                subtitles_data = parse_vtt(vtt_filename)
                # Limpeza: Apagar o arquivo depois de ler
                os.remove(vtt_filename)
            else:
                print("Nenhuma legenda encontrada.")

            return {
                "id": info.get('id'),
                "title": info.get('title'),
                "thumbnail": info.get('thumbnail'),
                "stream_url": info.get('url'),
                "subtitles": subtitles_data # <--- O OURO ESTÁ AQUI
            }

    except Exception as e:
        error_msg = str(e)
        print(f"Erro Python: {error_msg}")
        raise HTTPException(status_code=400, detail=f"Erro no backend: {error_msg}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)