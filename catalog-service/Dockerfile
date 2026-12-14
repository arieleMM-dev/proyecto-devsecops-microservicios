FROM node:22.11.0-alpine

WORKDIR /app
COPY package.json server.js ./
USER node

EXPOSE 8002
CMD ["node", "server.js"]
