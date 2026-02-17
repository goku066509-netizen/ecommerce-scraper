# Dockerfile
# 
# Multi-stage Docker build for Python web scraper application.
#
# Technology: Docker multi-stage build
# Why: Smaller final image, faster builds, better security
# 
# Stages:
# 1. Base: Python + system dependencies
# 2. Builder: Install Python packages
# 3. Final: Copy only necessary files

# ==============================================================================
# STAGE 1: BASE IMAGE
# ==============================================================================

# Technology: Python 3.11 slim image (Debian-based)
# Why Python 3.11: Latest stable, performance improvements
# Why slim: Smaller than full image (150MB vs 900MB)
# Alternative: python:3.11-alpine (smaller but compatibility issues)
FROM python:3.11-slim as base

# Set environment variables
# Technology: ENV instruction
# Why: Configure Python behavior for containers

# Prevent Python from writing .pyc files (bytecode)
# Why: Not needed in containers, saves space
ENV PYTHONDONTWRITEBYTECODE=1

# Prevent Python from buffering stdout/stderr
# Why: See logs immediately (important for Docker logs)
ENV PYTHONUNBUFFERED=1

# Set working directory
# Technology: WORKDIR instruction  
# Why: All subsequent commands run from this directory
WORKDIR /app

# Install system dependencies
# Technology: apt-get (Debian package manager)
# Why these packages:
# - wget, curl: Download ChromeDriver
# - gnupg: Verify package signatures
# - ca-certificates: SSL/TLS connections
# - chromium: Headless browser for Selenium
# - chromium-driver: WebDriver for Chromium
# - fonts: Render text in browser

RUN apt-get update && apt-get install -y \
    # Basic utilities
    wget \
    curl \
    gnupg \
    ca-certificates \
    # Chromium and driver
    chromium \
    chromium-driver \
    # Fonts (prevent rendering errors)
    fonts-liberation \
    # Clean up apt cache (reduce image size)
    && rm -rf /var/lib/apt/lists/*

# ==============================================================================
# STAGE 2: BUILDER (Python dependencies)
# ==============================================================================

FROM base as builder

# Install Python dependencies
# Technology: pip (Python package installer)
# Why --no-cache-dir: Don't store downloaded packages (saves space)

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ==============================================================================
# STAGE 3: FINAL IMAGE
# ==============================================================================

FROM base

# Copy Python packages from builder
# Technology: COPY --from (multi-stage build)
# Why: Only copy installed packages, not build artifacts
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
# Technology: COPY instruction
# Why: Add source code to container
COPY . .

# Create directories for logs and exports
# Technology: RUN mkdir
# Why: Ensure directories exist for file operations
RUN mkdir -p logs screenshots exports downloads

# Expose port
# Technology: EXPOSE instruction
# Why: Document which port the app listens on
# Note: Doesn't actually publish the port (use -p flag)
EXPOSE 8000

# Health check
# Technology: HEALTHCHECK instruction
# Why: Docker can monitor container health
# How: Check if API responds to /health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Default command
# Technology: CMD instruction
# Why: Run uvicorn server by default
# Note: Can be overridden in docker-compose.yml
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
