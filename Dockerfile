FROM python:3.11-slim

# Evita arquivos de cache e disponibiliza os logs imediatamente.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Aceita requirements gerado pelo PowerShell com ou sem BOM.
COPY requirements.txt ./
RUN python -c "from pathlib import Path; p=Path('requirements.txt'); b=p.read_bytes(); p.write_text(b.decode('utf-16' if b.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'), encoding='utf-8')" \
    && python -m pip install -r requirements.txt

# Somente os arquivos necessários para executar e testar a aplicação.
COPY app ./app
COPY static ./static
COPY templates ./templates
COPY fixtures ./fixtures
COPY tests ./tests

# Executa a aplicação com um usuário sem privilégios administrativos.
RUN mkdir -p /app/data && chown -R 10001:10001 /app
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
