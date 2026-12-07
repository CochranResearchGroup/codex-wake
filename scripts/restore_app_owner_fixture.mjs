// Disposable native adapter beneath the actual codex-bots HTTP service and
// recovery supervisor. Every tmux call names the fixture server explicitly.
import {execFileSync} from 'node:child_process';
import {mkdir, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const [servicePath, root, socket, mode] = process.argv.slice(2);
const {createBotService} = await import(pathToFileURL(servicePath));
const tmux = (...args) => execFileSync('tmux', ['-S', socket, ...args], {encoding:'utf8', stdio:['ignore','pipe','pipe']}).trim();
const bot = {id:'sample', name:'Sample', threadId:'original-thread', cwd:root};
function binding() {
  const line = tmux('list-panes','-t','=codex-bots:', '-F',
    '#{@codex-bots-owner} #{@codex-bots-bot-id} #{@codex-bots-thread-id} #{pane_current_command}');
  if(line !== 'codex-bots-service sample original-thread codex') throw Error('Fixture binding unavailable');
}
const stateDir = join(root, 'owner-' + mode);
await mkdir(stateDir, {mode:0o700});
if (mode !== 'live') {
  const recovery = {sample:{state:'failed', reason:'controller_missing', threadId:bot.threadId,
    eventId:'fixture-incident', attempts:[]}};
  await writeFile(join(stateDir,'state.json'), JSON.stringify({bots:[bot],submissions:{},sessionRequests:{},recovery}));
}
const native = {
  connected: true,
  async status() {return {connected:true,activity:'ready',requests:[]};},
  async commandCatalog(thread) {
    if(thread !== bot.threadId) throw Error('Wrong thread');
    binding();
    return {version:'fixture',commands:[]};
  },
  async recoveryObservation() {
    try {binding(); return {state:'healthy',threadId:bot.threadId};} catch {
      return {state:'controller_missing',threadId:bot.threadId,generation:'fixture-missing'};
    }
  },
  async recoverBot() {
    if(mode === 'live') throw Error('Unexpected launch');
    tmux('new-session','-d','-s','codex-bots','-n','recovered',join(root, 'codex'),'-c','import time;time.sleep(300)','resume',bot.threadId);
    tmux('set-option','-t','=codex-bots:','@codex-bots-owner','codex-bots-service');
    tmux('set-option','-w','-t','=codex-bots:','@codex-bots-bot-id',bot.id);
    tmux('set-option','-w','-t','=codex-bots:','@codex-bots-thread-id',bot.threadId);
    if(mode === 'late') await new Promise(resolve => setTimeout(resolve, 3800));
    return {ready:true,reconciled:true,draftState:'preserved'};
  },
};
const service = await createBotService({bots:[bot],native,stateDir,port:0,recoveryInterval:60000});
process.stdout.write(service.url + '\n');
process.on('SIGTERM', async () => {await service.close(); process.exit(0);});
