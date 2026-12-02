# Sulkee VS Coden sillat kontista isäntäkoneelle.
#
# VS Code tuo konttiin soketteja ja ympäristömuuttujia, joiden kautta kontista
# pääsee isännän git-tunnuksiin, SSH-avaimiin ja komentojen ajoon isännällä.
# Tämä skripti ladataan jokaisen bash-istunnon alussa (/etc/bash.bashrc), jolloin
# se poistaa sekä muuttujat että soketit. Kun VS Code liittyy konttiin
# (postAttachCommand), skripti ajetaan omana prosessinaan: silloin se poistaa
# vain soketit, koska unset ei vaikuta muihin prosesseihin. Muuttujat poistetaan
# VS Coden omista prosesseista devcontainer.json:n remoteEnv-asetuksella.
#
# Tämä on parhaan yrityksen suojaus: VS Code voi luoda soketit uudelleen
# (esim. ikkunan uudelleenlatauksessa). Varma ratkaisu on ajaa agentti
# erillisessä kontissa, johon VS Code ei liity.

unset VSCODE_IPC_HOOK_CLI VSCODE_GIT_IPC_HANDLE GIT_ASKPASS \
      VSCODE_GIT_ASKPASS_MAIN VSCODE_GIT_ASKPASS_NODE VSCODE_GIT_ASKPASS_EXTRA_ARGS \
      REMOTE_CONTAINERS_IPC REMOTE_CONTAINERS_SOCKETS REMOTE_CONTAINERS_DISPLAY_SOCK \
      WAYLAND_DISPLAY GPG_AGENT_INFO BROWSER SSH_AUTH_SOCK

find /tmp -maxdepth 2 -type s -user "$(id -u)" \( \
      -name 'vscode-ipc-*.sock' -o \
      -name 'vscode-git-*.sock' -o \
      -name 'vscode-ssh-auth-*.sock' -o \
      -name 'vscode-remote-containers-ipc-*.sock' \
    \) -delete 2>/dev/null || true