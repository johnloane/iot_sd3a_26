# FastAPI Deployment Guide: Cloudflare, EC2, Nginx, Docker, and Docker Compose

## 1. Register the Domain on Cloudflare

Purchase your desired domain through the [Cloudflare Registrar](https://www.cloudflare.com/domains/). Make sure that you disable auto renew so you don't get charged for renewal after one year.

![Turn off auto-renewal](image-1.png)

## 2. Launch the AWS EC2 Instance

Log in to the AWS console and make sure that you set your region to Ireland in the top right.
![Set region to Ireland](image-2.png)
Provision your Ubuntu EC2 instance.

![launch instance](image-3.png)

- Give your instance a name
- Choose Ubuntu instance if you want to follow this documentation
- Choose instance type t3.micro (the default) and make sure that you are selecting **Free tier eligible** instance types to keep the cost down
- **Key pair (login)** Create a new **RSA, .pem** keypair. You will use this to ssh into the instance

- **Security Groups:** Configure the attached Security Group to allow inbound traffic on **Port 22 (SSH)** for your access, and **Ports 80 (HTTP)** and **443 (HTTPS)** for web traffic.
- Press Launch instance
  ![launch instance](image-4.png)
- You should see your instance running.
  ![running instance](image-5.png)
- Note that you can stop, reboot, and terminate your instance at any time. When doing a lot of development it is nice to keep the instance running. When you are not using it you can stop it.
- When you restart it you will get a new IP address unless you pay for **elastic ip**. This will affect the set up in the next point where you will just need to set the A record in your DNS on Cloudflare to point to the current IP.

## 3. Point Cloudflare DNS to EC2

- Copy your public IP address from your EC2 instance
  ![public-ip-aws](image-6.png)

In the Cloudflare dashboard, navigate to the DNS settings for your domain.
![cloudflare-dns](image-7.png)

- Add an **A Record** with the name `@` (root) pointing to the IP address of your EC2 instance.
- Add a **CNAME** record with `www` in the Name field and `@` in the target field

## 4. Install Server Dependencies

SSH into your EC2 instance and install Nginx, Docker, and the `uv` package manager.

```bash
ssh -i "C:\path\to\your-key.pem" ubuntu@<Your-EC2-Public-IP>
```

```bash
sudo apt update && sudo apt install nginx docker.io -y
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 5. Secure AWS server with a Let's Encrypt SSL cert

To secure your AWS server with a Let's Encrypt SSL certificate, we will use a tool called **Certbot**. It automatically requests the free certificate and configures Nginx to use it.

Since we are using Cloudflare, ensure your Cloudflare SSL mode is currently set to Flexible (or temporarily set the DNS record to "DNS Only" / Gray Cloud) so the Let's Encrypt verification process can successfully reach your server over standard HTTP during the setup.

1.**Update the Nginx Server Name**

By default, Nginx doesn't know what domain it is serving. We need to add your domain to its configuration file so Certbot can find it. Open the default Nginx configuration file:

```bash
sudo vim /etc/nginx/sites-available/default
```

Find the line that says server_name \_; and replace the \_ with your actual domain name (e.g., server_name yourdomain.com www.yourdomain.com;).
Test the syntax and reload Nginx:

```bash
sudo nginx -t
sudo systemctl reload nginx
```

Verification: The nginx -t command outputs syntax is ok and test is successful.

2.**Install Certbot via Snap**

Ubuntu comes with a package manager called Snap, which is the officially recommended way to install the most up-to-date version of Certbot. Run these commands sequentially:

```bash
sudo snap install core; sudo snap refresh core
sudo snap install --classic certbot
sudo ln -s /snap/bin/certbot /usr/bin/certbot
```

Verification: The certbot command is now available globally on your server.

3.**Generate the SSL Certificate**

Run Certbot with the Nginx plugin, which will automatically fetch the certificate and modify your Nginx file to enable HTTPS on port 443:

```bash
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
```

Replace yourdomain.com with your actual domain.  
Certbot will ask for an email address (for renewal notices) and ask you to agree to the Terms of Service.  
Verification: The terminal displays a success message indicating your certificate and chain have been saved.

## 6. Create the FastAPI App and Dockerfile

Set up your project directory on the server. Write your FastAPI application (`main.py`) and a `Dockerfile` that leverages `uv` for fast dependency installation.

**Dockerfile:**

```dockerfile
FROM python:3.12-slim

# Pull the official uv binary into your image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy only the dependency files first to leverage Docker layer caching
COPY pyproject.toml uv.lock ./

# Install dependencies without looking for a local package
RUN uv sync --frozen --no-install-project

# Copy your flat application files
COPY main.py ./
COPY static/ ./static/
COPY templates/ ./templates/

# Use uv run to execute uvicorn within the uv environment
CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## 7. Remove the build system configuration

Open the pyproject.toml and locate he [build-system] block. Delete the entire section. It will look similar to this:

```bash
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

Also if you see a [project.scripts] section delete this section as well.

## 8. Configure Nginx Reverse Proxy

Create the Nginx configuration file in `/etc/nginx/sites-available/daefault` to intercept requests to your domain and forward them to your FastAPI container. Make sure you do this in the https section which you can identify by making sure that it mentions **port 443**.

**Nginx Configuration:**

```nginx
server {
    listen 80;
    server_name yourdomain.com www.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## 9. Build and Run the Docker Container

First add the project dependencies to the project.

```bash
uv add fastapi[standard] uvicorn jinja2
```

Build the image and run it, mapping the container's port 8000 to the host's port 8000.

```bash
sudo docker build -t my-fastapi-app .
sudo docker run -d -p 8000:8000 --name fastapi-container my-fastapi-app
```

To test everything, go to the url of your site and see that it is serving up the index.html page that shows the state of the PIR sensor and allows you to control the buzzer.

## 10. Stop and delete the Docker Container and Image

We are going to now use Docker Compose to run our FastAPI server and an MQTT server. In order to avoid conflicts we will first stop the running Docker container and remove the container and the Docker image.

```bash
sudo docker stop sd3b-fastapi-container
sudo docker rm -f sd3b-fastapi-container
sudo docker rmi sd3b-fastapi-app
```

## 11. Install Docker Compose

1.Add Docker's GPG key

First, install the prerequisites and download Docker's security key so your system trusts the new repository. Run these commands one by one:

```bash
sudo apt-get update
sudo apt-get install ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

2.Add the official Docker repository

Next, add the repository to your system's package sources. Copy and paste this entire block as one command:

```bash
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
```

3.Install the Compose plugin

Now that the repository is linked, update your package list and install the plugin.

```bash
sudo apt-get update
sudo apt-get install docker-compose-plugin
```

## 12. Multi-Container Architecture (Docker Compose)

Transitioning from a single Docker container to a docker-compose.yml setup allows the FastAPI app and Mosquitto broker to communicate over an internal Docker network while exposing only the necessary ports to the outside world.

Create a docker-compose.yml file in your project root:

```YAML
services:
  fastapi_app:
    build: .
    ports:
      - "8000:8000"
    depends_on:
      - mosquitto
    environment:
      # Use the broker's service name as the host on the internal network
      - MQTT_HOST=mosquitto

  mosquitto:
    image: eclipse-mosquitto:latest
    ports:
      - "1883:1883" # Expose the standard MQTT port to the host
    volumes:
      - ./mosquitto/config:/mosquitto/config
```

Next, configure Mosquitto to accept external connections from your Raspberry Pi. Create a configuration file at ./mosquitto/config/mosquitto.conf:

```Plaintext
listener 1883
allow_anonymous true
```

(Note: allow_anonymous true is useful for testing and initial lab exercises. For production, switch this to false and mount a password file).

Start the new multi-container setup:

```bash
sudo docker compose up -d
```

If you now type sudo docker ps you should see two services running - and MQTT server and your fastapi app

## 13. What to do when things go wrong

When you run your Docker Compose and your fastapi app is giving errors you need to investigate the Docker logs.

```bash
sudo docker compose logs sd3b_fastapi_app
```

Read closely and you will find what is wrong

## 14. Add MQTT to your FastAPI app

## 15. Open Port 1883 on your EC2 Instance
