#!/bin/bash
cd /home/hermes/projects/mq-scanner
source .venv/bin/activate
echo "Starting MQ Scanner dashboard at http://localhost:8502"
streamlit run dashboard.py --server.port 8502 --server.headless true --server.address localhost
