# AgentCore Runtime platform V2 + X86_64 (native on amd64 EC2).
# Browser tool uses Playwright connect_over_cdp → remote AgentCore Browser;
# do NOT playwright-install Chromium here (breaks CodeBuild asset builds).
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agent.py gateway_client.py ./

EXPOSE 8080
CMD ["python", "agent.py"]
