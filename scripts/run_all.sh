#!/usr/bin/env bash
# One-shot startup: pipeline -> train model -> backend -> frontend.
# Run from the project root: bash scripts/run_all.sh
set -e

echo "=== 1. Installing dependencies ==="
pip install -r requirements.txt

echo "=== 2. Running data pipeline ==="
python data_pipeline/main.py

echo "=== 3. Training salary model ==="
python models/train_salary_model.py

echo "=== 4. Starting FastAPI backend (background, port 8000) ==="
uvicorn backend.main:app --port 8000 &
BACKEND_PID=$!
sleep 3

echo "=== 5. Starting Streamlit frontend (port 8501) ==="
trap "kill $BACKEND_PID" EXIT
streamlit run frontend_streamlit/app.py
