const localtunnel = require('localtunnel');
const port = process.env.PORT || 8000;

localtunnel({ port }, (err, tunnel) => {
  if (err) {
    console.error('TUNNEL_ERR=' + err.message);
    process.exit(1);
  }
  console.log('TUNNEL_URL=' + tunnel.url);
  console.log('LOCAL_PORT=' + port);
  tunnel.on('error', (e) => console.error('TUNNEL_ERR=' + e.message));
});
