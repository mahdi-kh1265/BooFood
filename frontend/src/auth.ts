import 'core-js/actual/typed-array/to-base64.js';
import 'core-js/actual/typed-array/from-base64.js';
import { ScramClient } from '@stdx/crypto/scram';

export async function signIn(api: Function, username: string, password: string) {
  const client = new ScramClient({ hash: 'SHA-256', user: username, password });
  const started = await api('/auth/scram/begin', 'POST', { first: client.clientFirst() });
  if (!/(?:^|,)i=600000(?:,|$)/.test(started.server_first)) {
    throw new Error('Unsupported sign-in parameters. Reload the app.');
  }
  const final = await client.clientFinal(started.server_first);
  const result = await api('/auth/scram/finish', 'POST', { challenge_id: started.challenge_id, final });
  await client.verify(result.server_final);
  return result;
}
