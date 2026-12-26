# AgentCore Runtime platform V2 + X86_64 (native on amd64 EC2).
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py gateway_client.py ./

EXPOSE 8080
CMD ["python", "app.py"]
