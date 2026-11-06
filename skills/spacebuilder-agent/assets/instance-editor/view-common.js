import * as THREE from 'three';
export const $=id=>document.getElementById(id);
export const rows=m=>Array.from({length:4},(_,i)=>Array.from({length:4},(_,j)=>m.elements[j*4+i]));
export const fromRows=m=>new THREE.Matrix4().set(...m.flat());
export function message(text,error=false){$('status').textContent=text;$('status').classList.toggle('error',error);}
