# WSL Setup Guide

## Installing WSL2

Open PowerShell as Administrator:

```powershell
wsl --install
```

This installs Ubuntu by default. To choose a specific distribution:

```powershell
wsl --install -d Ubuntu-22.04
```

Restart your computer after installation.

## Initial Ubuntu configuration

```bash
# Update packages
sudo apt update && sudo apt upgrade -y

# Install essential tools
sudo apt install -y build-essential curl wget git python3 python3-pip python3-venv
```

## VS Code Remote - WSL

1. Install [VS Code](https://code.visualstudio.com/) on Windows
2. Install the **WSL** extension (`ms-vscode-remote.remote-wsl`)
3. Open VS Code, press `Ctrl+Shift+P`, select **WSL: Connect to WSL**
4. Open a terminal in VS Code — it runs inside WSL

## Docker Desktop integration

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) on Windows
2. In Docker Desktop settings, enable **WSL 2 based engine**
3. Under **Resources > WSL Integration**, enable your distribution
4. Verify: `docker --version` inside WSL

## Managing environment variables

For persistent variables, add them to `~/.bashrc`:

```bash
echo 'export DEEPSEEK_API_KEY="sk-your-key"' >> ~/.bashrc
source ~/.bashrc
```

For project-specific variables, use `.env` files:

```bash
cp .env.example .env
# Edit .env with your values
```

## File system considerations

- Store projects on the Linux filesystem (`~/projects/`) for best performance
- Accessing `/mnt/c/...` (Windows filesystem) is significantly slower
- Use `wslpath` to convert between Windows and Linux paths:

```bash
wslpath -u "C:\Users\you\project"    # -> /mnt/c/Users/you/project
wslpath -w ~/project                  # -> \\wsl$\Ubuntu\home\you\project
```

## Line endings

Configure Git to handle line endings correctly:

```bash
git config --global core.autocrlf input
```

Add a `.gitattributes` file (already included in this project):

```
* text=auto eol=lf
*.sh text eol=lf
*.bat text eol=crlf
```

## Troubleshooting

### WSL not starting

```powershell
# Check WSL status
wsl --status

# Update WSL
wsl --update

# Reset if needed
wsl --shutdown
```

### DNS resolution issues

```bash
# Create or edit /etc/wsl.conf
sudo tee /etc/wsl.conf << 'EOF'
[network]
generateResolvConf = false
EOF

# Set DNS manually
sudo rm /etc/resolv.conf
echo "nameserver 8.8.8.8" | sudo tee /etc/resolv.conf
```

### Slow filesystem access

Move your project to the Linux filesystem:

```bash
cp -r /mnt/c/Users/you/project ~/project
cd ~/project
```

### Memory limits

Create or edit `%UserProfile%\.wslconfig` on Windows:

```ini
[wsl2]
memory=8GB
processors=4
swap=4GB
```

Then restart WSL: `wsl --shutdown`
