#!/bin/bash
cd "$(dirname "$0")"
echo "Drive Drop a arrancar..."
python3 -c "import requests" 2>/dev/null || python3 -m pip install --user requests
python3 -c "import tkinterdnd2" 2>/dev/null || python3 -m pip install --user tkinterdnd2 || echo "Sem tkinterdnd2: usa o botao Escolher ficheiros."
python3 app.py
