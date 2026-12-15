FROM node:22.24.0-alpine

ENV NODE_ENV=production

WORKDIR /app
COPY package.json server.js ./
USER node

EXPOSE 8002
CMD ["node", "server.js"]
