# Day 29: clean install, then go public

Release · planned Sun 13 Dec

**Why today matters.** Your laptop has three weeks of accidental setup that the README doesn't mention. Today you find it by installing from the README as a stranger would, then you check nothing private is in the code's history, and you make the repo public.

## Learn first

- **A fresh Linux user** is a cheap "new computer": no `.bashrc` changes, no installed tools in its home folder, no keys.
- **Git remembers everything.** A key committed and deleted in week 1 is still in the history. Scanners like gitleaks search every past commit.
- **A license** tells others what they may do with your code. Without one, nobody may legally reuse it. MIT is the common choice for "use it freely, keep my name on it".

## Do it

1. Stop your own services so ports are free (Ollama can keep running):

```bash
systemctl --user stop ctxd ctx-public ctx-dashboard
docker stop qdrant
```

2. Create a test user and follow the README as them, word for word:

```bash
sudo adduser ctxtest
sudo usermod -aG docker ctxtest
su - ctxtest
```

Every time you have to do something the README didn't say, stop and add it to the README. Docker container names are shared between users, so the test user's Qdrant container needs a different name (for example `qdrant-test`) while yours exists. Put that in the README as an option.

3. When the test user gets a passing eval with a few memories of their own, clean up:

```bash
exit                                   # back to your user
docker rm -f qdrant-test 2>/dev/null
sudo deluser --remove-home ctxtest
docker start qdrant && systemctl --user start ctxd ctx-public ctx-dashboard
```

4. Scan for secrets in all history:

```bash
cd ~/code/context-layer
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo -v
grep -rif ~/.config/ctx/sensitive_terms.txt --exclude-dir=.venv --exclude-dir=node_modules . || echo "no sensitive terms found"
```

If anything real turns up, rotate that key first (make a new one, delete the old one), then ask your agent to help you remove it from history before going public.

5. Add `LICENSE` (MIT: `gh repo license view mit` prints the text, then fill in your name and the year), and check `.gitignore` covers `.env.local` and data folders.

6. Tag and publish:

```bash
git tag -a v0.1.0 -m "first usable release"
git push --tags
gh repo edit --visibility public --accept-visibility-change-consequences
```

## Check it worked

- The test user reached a working setup using only the README.
- gitleaks reports no leaks, and the grep finds no sensitive terms.
- The repo page on GitHub is public, shows the README, the MIT license, and release v0.1.0.
- `context-vault` is still private: `gh repo view context-vault --json visibility`.

## Log

How many steps did the README miss? That number is a good measure of how much you'd learned without noticing.
