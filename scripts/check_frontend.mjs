import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
function check(directory) {
  for (const entry of readdirSync(directory,{withFileTypes:true})) {
    const path=join(directory,entry.name);
    if(entry.isDirectory())check(path);
    else if(entry.name.endsWith('.js')) {
      const result=spawnSync(process.execPath,['--check',path],{encoding:'utf8'});
      if(result.status) {process.stderr.write(result.stderr);process.exit(result.status);}
    }
  }
}
check('static');
console.log('All frontend JavaScript modules passed syntax checks.');
