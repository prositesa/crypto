"use strict";
const crypto = require("node:crypto");
const {subtle} = crypto.webcrypto;
const utf8 = s => new TextEncoder().encode(s);
const b64 = b => Buffer.from(b).toString("base64url");
const canonical = value => JSON.stringify(value, Object.keys(value).sort());
function fixtureKey(n) {
  const scalar = Buffer.alloc(32); scalar[31] = n;
  const ec = crypto.createECDH("prime256v1"); ec.setPrivateKey(scalar);
  const raw = ec.getPublicKey(undefined, "uncompressed");
  return {scalar, raw, jwk: {kty:"EC",crv:"P-256",x:b64(raw.subarray(1,33)),y:b64(raw.subarray(33,65)),d:b64(scalar)}};
}
async function derive(privateKey, publicKey, intakeId, venue, purpose) {
  const bits = await subtle.deriveBits({name:"ECDH",public:publicKey},privateKey,256);
  const ikm = await subtle.importKey("raw",bits,"HKDF",false,["deriveKey"]);
  return await subtle.deriveKey({name:"HKDF",hash:"SHA-256",salt:utf8(intakeId),info:utf8(`trader-venue-key-v1|${venue}|${purpose}`)},ikm,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);
}
(async()=>{
 const server=fixtureKey(1),client=fixtureKey(2);
 const privateAlgorithm={name:"ECDH",namedCurve:"P-256"};
 const serverPrivate=await subtle.importKey("jwk",server.jwk,privateAlgorithm,false,["deriveBits"]);
 const clientPrivate=await subtle.importKey("jwk",client.jwk,privateAlgorithm,false,["deriveBits"]);
 const serverPublic=await subtle.importKey("raw",server.raw,privateAlgorithm,true,[]);
 const clientPublic=await subtle.importKey("raw",client.raw,privateAlgorithm,true,[]);
 const cases=[
  {venue:"okx",purpose:"CONNECT",intake_id:"00112233445566778899aabbccddeeff",credentials:{api_key_id:"SYNTHETIC_OKX_ID",secret:"SYNTHETIC_INTAKE_SECRET_PUBLIC",passphrase:"SYNTHETIC_PASSPHRASE_PUBLIC"}},
  {venue:"bybit",purpose:"RENEW",intake_id:"ffeeddccbbaa99887766554433221100",credentials:{api_key_id:"SYNTHETIC_BYBIT_ID",secret:"SYNTHETIC_BYBIT_SECRET_PUBLIC"}}
 ];
 const vectors=[];
 for(const item of cases){
  const {venue,purpose,intake_id,credentials}=item;
  const aad=canonical({v:1,intake_id,venue,purpose});
  const plaintext=canonical(credentials);
  const iv=Buffer.from("000102030405060708090a0b","hex");
  const clientKey=await derive(clientPrivate,serverPublic,intake_id,venue,purpose);
  const ciphertext=await subtle.encrypt({name:"AES-GCM",iv,additionalData:utf8(aad),tagLength:128},clientKey,utf8(plaintext));
  const serverKey=await derive(serverPrivate,clientPublic,intake_id,venue,purpose);
  const opened=await subtle.decrypt({name:"AES-GCM",iv,additionalData:utf8(aad),tagLength:128},serverKey,ciphertext);
  if(Buffer.from(opened).toString("utf8")!==plaintext)throw new Error("public fixture server interoperability mismatch");
  const envelope=canonical({v:1,intake_id,venue,purpose,ephemeral_public_key:b64(client.raw),iv:b64(iv),ciphertext:b64(ciphertext)});
  vectors.push({...item,server_public_key_b64url:b64(server.raw),client_public_key_b64url:b64(client.raw),aad_utf8:aad,aad_sha256:crypto.createHash("sha256").update(aad).digest("hex"),salt_utf8:intake_id,info_utf8:`trader-venue-key-v1|${venue}|${purpose}`,iv_hex:iv.toString("hex"),ciphertext_tag_b64url:b64(ciphertext),envelope_utf8:envelope,envelope_sha256:crypto.createHash("sha256").update(envelope).digest("hex"),plaintext_utf8:plaintext,plaintext_sha256:crypto.createHash("sha256").update(plaintext).digest("hex"),expected_check_hmac_hex:crypto.createHmac("sha256",credentials.secret).update("SYNTHETIC_READ_CHECK").digest("hex"),webcrypto_server_verification:true});
 }
 console.log(JSON.stringify({status:"INDEPENDENT_NATIVE_WEBCRYPTO_PUBLIC_TEST_FIXTURE_ONLY",node:process.version,versions:process.versions,platform:process.platform,arch:process.arch,server_scalar_hex:server.scalar.toString("hex"),client_scalar_hex:client.scalar.toString("hex"),provenance:"Explicit synthetic public scalars1and2; no account credential or production key; WebCrypto APIs only derive/encrypt/decrypt; no product source imported",cases:vectors},null,2));
})().catch(error=>{console.error(error);process.exitCode=1;});
