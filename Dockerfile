FROM python:3.10-slim

# Set timezone
ENV TZ=Asia/Kolkata
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -r trader

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir streamlit plotly

# Copy application code
COPY . .

# Set permissions
RUN chown -R trader:trader /app

# Switch to non-root user
USER trader

# Create directories for persistence
RUN mkdir -p logs cache

# Default command (overridden by docker-compose)
CMD ["python", "main.py", "--run", "--loop"]
