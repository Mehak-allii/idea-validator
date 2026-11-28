# Machine setup: Windows + WSL Ubuntu, everything on D:

Idea: Ubuntu (WSL2) is installed **on D:**. Docker Engine, minikube, Jenkins, images, volumes and the project all live **inside that Ubuntu**, so they all sit on D:. **Do not install Docker Desktop**: it stores its data on C:.

Only two tiny things stay on C:: the WSL program itself and the config file `C:\Users\<you>\.wslconfig`.

---

## A. PowerShell (Run as Administrator)

### A1. Enable/update WSL
```powershell
wsl --install --no-distribution     # skip if WSL is already enabled; reboot if asked
wsl --update
wsl --list --verbose                # see what is installed
```

### A2. Clean up old Docker Desktop leftovers (frees space on C:)
If `wsl --list --verbose` shows `docker-desktop` or `docker-desktop-data`:
```powershell
wsl --unregister docker-desktop
wsl --unregister docker-desktop-data
```

### A3. Install Ubuntu 24.04 on D:
```powershell
New-Item -ItemType Directory -Force D:\WSL
wsl --install -d Ubuntu-24.04 --location D:\WSL\Ubuntu-24.04
```
It asks you to create a Linux username and password. Remember them.

**If `--location` gives "unknown option"** (older WSL), install normally and then move it to D:
```powershell
wsl --install -d Ubuntu-24.04          # create user, then type `exit`
wsl --shutdown
wsl --export Ubuntu-24.04 D:\WSL\ubuntu.tar
wsl --unregister Ubuntu-24.04          # removes the copy on C:
wsl --import Ubuntu-24.04 D:\WSL\Ubuntu-24.04 D:\WSL\ubuntu.tar --version 2
Remove-Item D:\WSL\ubuntu.tar
```
(After `--import` you log in as root; step B1 sets your normal user back as the default.)

**If you already have an Ubuntu on C: with files you need**, use the same export → unregister → import commands. The export file is your backup.

### A4. Give WSL enough memory, with its swap on D:
Create `C:\Users\<you>\.wslconfig` (open it with `notepad $env:USERPROFILE\.wslconfig`):
```ini
[wsl2]
memory=10GB
processors=6
swap=4GB
swapFile=D:\\WSL\\swap.vhdx
```
On a 16 GB laptop use `memory=10GB`. On an 8 GB laptop use `memory=6GB` and start minikube with `--memory=4096`.
```powershell
wsl --shutdown
wsl -d Ubuntu-24.04
```

---

## B. Inside Ubuntu

### B1. systemd + default user
```bash
sudo tee /etc/wsl.conf >/dev/null <<EOF
[boot]
systemd=true
[user]
default=$USER
EOF
```
If you came from `--import` you are root, so replace `$USER` with your username. Then in PowerShell: `wsl --terminate Ubuntu-24.04` and reopen Ubuntu.

### B2. Docker Engine (official repo)
```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```
Close Ubuntu. In PowerShell run `wsl --terminate Ubuntu-24.04`, reopen Ubuntu, then:
```bash
docker run --rm hello-world
docker compose version
```

### B3. Kubernetes and other tools
```bash
# kubectl
curl -LO "https://dl.k8s.io/release/$(curl -Ls https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -m 0755 kubectl /usr/local/bin/kubectl && rm kubectl
# minikube
curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
sudo install minikube-linux-amd64 /usr/local/bin/minikube && rm minikube-linux-amd64
# Trivy (image scanner)
curl -sfL https://raw.githubusercontent.com/aquasecurity/trivy/main/contrib/install.sh | sudo sh -s -- -b /usr/local/bin
# Python, git, GitHub CLI, unzip
sudo apt-get install -y python3.12 python3.12-venv python3-pip git gh unzip
# Node 20 (for the React UI in Phase 3)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash - && sudo apt-get install -y nodejs
# check
kubectl version --client && minikube version && trivy --version && node -v && python3.12 -V
```

### B4. Git identity (each member, on their own machine)
```bash
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"     # same email as your GitHub account
git config --global core.autocrlf input
gh auth login
```

### B5. Start the cluster (Calico so NetworkPolicy is enforced)
```bash
minikube start --driver=docker --cni=calico --cpus=4 --memory=8192
minikube addons enable metrics-server
minikube addons enable ingress
minikube addons enable registry
kubectl get pods -A        # wait until everything is Running (calico-*, coredns, ingress-nginx, registry)
```

---

## C. VS Code (installed on D:)
1. Run the VS Code **User Installer** and choose `D:\Programs\Microsoft VS Code` as the location.
2. Install the **WSL** extension.
3. From Ubuntu, `cd ~/work/idea-validator && code .`. This opens the Linux folder (which lives on D:) in Windows VS Code.

Your files are also visible in Windows Explorer at `\\wsl$\Ubuntu-24.04\home\<user>\work`. Edit them from VS Code, **not** by copying between `C:`/`D:` and Linux.

---

## D. Jenkins (Phase 1, Sunday)
```bash
cd ~/work/idea-validator
./jenkins/run_jenkins.sh                     # prints the initial admin password
kubectl config view --flatten --minify > ~/jenkins-kubeconfig
```
1. Open **http://localhost:8090** in Windows → paste the password → **Install suggested plugins** → create the admin user.
2. **Manage Jenkins → Credentials → System → Global → Add credentials**
   - Kind **Secret file**, file `~/jenkins-kubeconfig`, ID **`kubeconfig`**. (To reach it from Windows, use `\\wsl$\Ubuntu-24.04\home\<user>\jenkins-kubeconfig`.)
   - Kind **Username with password**: your GitHub username plus a **personal access token** (repo scope), ID **`github`**.
3. **New Item → `idea-validator` → Pipeline**
   - Pipeline → *Pipeline script from SCM* → Git → repo URL, credentials `github`, branch `*/main`, Script Path `Jenkinsfile` → Save.
4. Click **Build Now** once. This registers the 2-minute polling and the nightly trigger.

---

## E. Every time you start working
```bash
minikube start                   # cluster (data persists)
./scripts/registry_proxy.sh      # registry on localhost:5000 (safe to re-run)
docker start jenkins             # if it isn't already running
kubectl get pods -n idea-validator
```

## F. Keeping D: tidy
```bash
docker system prune -f           # remove stopped containers / dangling images
minikube ssh -- docker system prune -f
```
The Ubuntu disk file (`D:\WSL\Ubuntu-24.04\ext4.vhdx`) grows but never shrinks by itself. To compact it, run this in PowerShell as Admin:
```powershell
wsl --shutdown
diskpart
# inside diskpart:
select vdisk file="D:\WSL\Ubuntu-24.04\ext4.vhdx"
compact vdisk
exit
```
