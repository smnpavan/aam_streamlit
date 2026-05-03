@echo off
REM Launch the Mango Orders dashboard on Windows
cd /d "%~dp0"

REM Install dependencies on first run (idempotent)
python -m pip install --quiet -r requirements.txt

REM Launch Streamlit (will open browser at http://localhost:8501)
python -m streamlit run app.py
