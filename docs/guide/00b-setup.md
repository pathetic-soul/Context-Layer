# Day 0, part 2: set up your toolkit

About 90 minutes. At the end, every tool in the check table at the bottom answers.

## The ten terminal commands you need

| Command | What it does |
| --- | --- |
| `pwd` | Shows which folder you are in |
| `ls -la` | Lists files, including hidden ones that start with a dot |
| `cd ~/code` | Moves into a folder. `~` is your home folder, `cd ..` goes up one |
| `mkdir -p ~/code` | Makes a folder, and its parents if needed |
| `cat file.txt` | Prints a file |
| `nano file.txt` | Edits a file in the terminal. Ctrl+O saves, Ctrl+X exits |
| `code .` | Opens the current folder in VS Code |
| `sudo <command>` | Runs a command as administrator. It asks for your password |
| Ctrl+C | Stops the program running in the terminal |
| Up arrow | Brings back the previous command |

Lines in this guide that start with `#` inside a code block are comments. You don't type them.

## Step 1: check the machine

```bash
lsb_release -a      # expect Ubuntu 24.04 or newer
nvidia-smi          # expect your RTX 4050 and a driver version
free -h             # expect about 62 GiB total
```

If `nvidia-smi` says "command not found", install the driver first: open **Software & Updates → Additional Drivers**, pick the recommended NVIDIA driver, and reboot.

## Step 2: basic packages and git

```bash
sudo apt update
sudo apt install -y git curl build-essential sqlite3 jq gh
git config --global user.name "Nishkarsh Jain"
git config --global user.email "you@example.com"   # the email on your GitHub account
git config --global init.defaultBranch main
gh auth login        # choose GitHub.com, HTTPS, log in with a browser
```

`jq` prints JSON nicely. You'll pipe curl output into it: `curl ... | jq`.

## Step 3: uv and Python

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.bashrc      # or open a new terminal
uv --version
uv python install 3.12
```

## Step 4: Docker

```bash
sudo apt install -y docker.io docker-compose-v2
sudo usermod -aG docker $USER
```

Log out and log back in. This lets you run Docker without `sudo`. Then test it:

```bash
docker run --rm hello-world   # expect "Hello from Docker!"
```

## Step 5: Ollama and the embedding model

Skip the install line if `ollama --version` already works.

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama --version
ollama pull nomic-embed-text
ollama list           # nomic-embed-text should be listed
```

## Step 6: Node.js

You need Node for the dashboard (week 3) and for the MCP Inspector (day 6). Install it with nvm, which lets you switch versions. Copy the current install line from the [nvm README](https://github.com/nvm-sh/nvm#installing-and-updating), open a new terminal, then:

```bash
nvm install --lts
node --version
npx --version
```

## Step 7: editor and agents

Install VS Code from code.visualstudio.com, then add the **Python** and **Ruff** extensions. Check your agents:

```bash
claude --version
codex --version
```

## Check it worked

| Command | Expected |
| --- | --- |
| `git --version` | A version number |
| `gh auth status` | "Logged in to github.com" |
| `uv --version` | A version number |
| `docker run --rm hello-world` | "Hello from Docker!" with no `sudo` |
| `ollama list` | `nomic-embed-text` in the list |
| `node --version` | v22 or higher |
| `nvidia-smi` | Your GPU |

## Log entry

Write your first three lines in a scratch note for now. The repo, and `LEARNING.md`, are created on Day 1.
