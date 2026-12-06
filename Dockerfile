# One container image for ALL our services. Each Cloud Run service runs it with
# a different start command (see deploy/deploy.sh).
# A Dockerfile is a recipe: start from a base image, add our code, set defaults.

# Start from an official small Linux image that already has Python 3.13.
FROM python:3.13-slim

# Print Python output right away (so it shows up in Cloud Logging without delay).
ENV PYTHONUNBUFFERED=1
# Listen on all network interfaces inside the container (Cloud Run needs this), on port 8080.
ENV HOST=0.0.0.0
ENV PORT=8080

# Work inside the /app folder.
WORKDIR /app

# Install the Python libraries first (Docker caches this step if requirements.txt didn't change).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Create a normal (non-admin) user, so our code doesn't run as "root". Safer.
RUN useradd --create-home appuser

# Copy the rest of our code, owned by that user.
COPY --chown=appuser:appuser . .

# From here on, run as the normal user.
USER appuser

# Default start command: the Coordinator's chat page. Other services override this.
CMD ["adk", "web", "--host", "0.0.0.0", "--port", "8080", "--session_service_uri", "memory://", "--artifact_service_uri", "memory://", "agents/coordinator"]
