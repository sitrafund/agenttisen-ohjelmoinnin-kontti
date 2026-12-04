FROM node:22

# Asenna Claude Code
RUN npm install -g @anthropic-ai/claude-code@latest

# Luo hakemistot oikeilla omistusoikeuksilla ennen volyymien liittämistä.
RUN mkdir -p /home/node/.vibe /home/node/.claude \
    && chown -R node:node /home/node/.vibe /home/node/.claude

# Sulje VS Coden sillat isäntäkoneelle jokaisen bash-istunnon alussa.
# Skripti on rootin omistama, joten agentti (käyttäjä node) ei voi muokata sitä.
COPY kovennus.sh /etc/kovennus.sh
RUN chmod 644 /etc/kovennus.sh \
    && sed -i '1i . /etc/kovennus.sh' /etc/bash.bashrc