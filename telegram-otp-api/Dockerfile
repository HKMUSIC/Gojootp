FROM python:3.10

WORKDIR /app

# Prevent python from writing .pyc files and having stdout buffered
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy everything including your .session file
COPY . .

# Render detects the listening port from the process.
# We'll bind uvicorn to 10000.
EXPOSE 10000

CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "10000"]
