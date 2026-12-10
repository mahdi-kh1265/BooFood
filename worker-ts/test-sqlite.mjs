// Synthetic integration adapter only. Production binds Cloudflare D1 directly.
import {DatabaseSync} from 'node:sqlite';
export function sqliteBinding(path){
  const sqlite=new DatabaseSync(path);sqlite.exec('PRAGMA foreign_keys=ON');
  return {close:()=>sqlite.close(),prepare(sql){let args=[];return {sql,get args(){return args},bind(...values){args=values;return this},async first(){return sqlite.prepare(sql).get(...args)||null},async all(){return {results:sqlite.prepare(sql).all(...args)}},async run(){return sqlite.prepare(sql).run(...args)}}},async batch(statements){sqlite.exec('BEGIN');try{const result=statements.map(s=>({results:sqlite.prepare(s.sql).all(...s.args)}));sqlite.exec('COMMIT');return result}catch(error){sqlite.exec('ROLLBACK');throw error}}};
}
