# Dockerfile for Easorar SaaS Provisioning Agent (FastAPI)
# Built on odoo:19.0 to leverage native pg_dump and psycopg2 without apt mirror dependencies
FROM odoo:19.0

USER root

# Set working directory
WORKDIR /app

# Copy requirements and install via pip
COPY requirements.txt .
RUN python3 -m pip install --no-cache-dir --break-system-packages --ignore-installed --default-timeout=120 --retries 5 -r requirements.txt

# Copy application code
COPY app/ ./app/

RUN mkdir -p /backups /var/lib/odoo/backups && chown -R odoo:odoo /app /backups /var/lib/odoo/backups && chmod 775 /backups

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

USER odoo

# Expose port (default FastAPI/uvicorn)
EXPOSE 8000

# Command to run the service
CMD ["python3", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
