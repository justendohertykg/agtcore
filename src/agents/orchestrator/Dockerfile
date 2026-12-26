# One Runtime image: orchestrator + nested sub_agents packaged together.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agent.py ./
COPY sub_agents ./sub_agents
EXPOSE 8080
CMD ["python", "agent.py"]
