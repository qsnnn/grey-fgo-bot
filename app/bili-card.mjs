import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { pathToFileURL } from 'node:url';

export async function renderBiliCard(post, output) {
  const python = process.env.FGO_BILI_PYTHON || (process.platform === 'win32'
    ? fileURLToPath(new URL('./data/astrbot/venv/Scripts/python.exe', import.meta.url)) : 'python');
  return await new Promise((resolve, reject) => {
    const child = spawn(python, [fileURLToPath(new URL('./render-bili-dynamic.py', import.meta.url)), fileURLToPath(output)],
      { stdio: ['pipe', 'pipe', 'ignore'], windowsHide: true });
    let result = '';
    child.stdout.on('data', chunk => { result += chunk; });
    const timer = setTimeout(() => { child.kill(); reject(new Error('Bili card render timed out')); }, 180000);
    child.once('error', error => { clearTimeout(timer); reject(error); });
    child.once('close', code => {
      clearTimeout(timer);
      if (code !== 0) return reject(new Error('Bili card rendering failed'));
      try { resolve(JSON.parse(result)); } catch { reject(new Error('Invalid Bili render manifest')); }
    });
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify(post));
  });
}

export async function prepareBiliReply(post, name, directory, renderer = renderBiliCard) {
  if (!/^\d+\.json$/.test(name)) throw new Error('Invalid dynamic queue name');
  const image = new URL(name.replace('.json', '.card.png'), directory);
  const manifest = await renderer(post, image);
  const parts = manifest?.parts?.map(path => ({image: pathToFileURL(path), text: ''})) || [{image, text: ''}];
  return { image, text: '', parts };
}

export async function sendBiliParts(reply, start, send, checkpoint) {
  const parts = reply.parts || [reply];
  for (let index = start; index < parts.length; index++) {
    await send(parts[index]);
    await checkpoint(index + 1);
  }
}
