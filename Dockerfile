FROM python:3.13-slim

WORKDIR /app

# Najpierw kopiujemy tylko plik z zależnościami (żeby wykorzystać cache warstw)
COPY requirements.txt .

# Instalujemy biblioteki
RUN pip install --no-cache-dir -r requirements.txt && python -m pip check

# Dopiero na końcu kopiujemy resztę kodu aplikacji
COPY api_v2.py public_launch.py ./
COPY gaming36.py ./
COPY tools/rc2_runtime_inventory.py ./rc2_runtime_inventory.py

# Uruchomienie aplikacji (Render domyślnie przekazuje port w zmiennej PORT)
CMD python rc2_runtime_inventory.py && exec uvicorn api_v2:app --host 0.0.0.0 --port ${PORT:-10000}
