import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
const canvas=document.getElementById('modelCanvas'),host=canvas.parentElement,status=document.getElementById('modelStatus');let renderer;
try{renderer=new THREE.WebGLRenderer({canvas,antialias:true});}catch{status.textContent='WebGL을 사용할 수 없어요. SVG 도면을 확인해 주세요.';}
if(renderer){renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setClearColor(0xffffff);renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=.9;canvas.style.opacity='1';const scene=new THREE.Scene();const camera=new THREE.OrthographicCamera(-1.5,1.5,1.2,-1.2,.1,30);scene.add(new THREE.HemisphereLight(0xffffff,0x8d8d98,2));const key=new THREE.DirectionalLight(0xffffff,2.2);key.position.set(-3,5,4);scene.add(key);const loader=new GLTFLoader();let model=null,token=0;
 const draw=()=>renderer.render(scene,camera);
 function view(name){const points={front:[0,.76,6],side:[6,.76,0],back:[0,.76,-6],perspective:[3,2.5,5]};camera.position.set(...points[name]);camera.lookAt(0,.76,0);draw();}
 function resize(){const w=host.clientWidth,h=host.clientHeight;renderer.setSize(w,h,false);camera.left=-1.2*w/h;camera.right=1.2*w/h;camera.updateProjectionMatrix();draw();}
 async function load(id){const own=++token;status.textContent='모델을 불러오는 중…';try{const gltf=await loader.loadAsync(`/static/assets/${id}.glb`);if(own!==token)return;if(model){scene.remove(model);model.traverse(n=>{if(n.isMesh){n.geometry.dispose();n.material.dispose();}});}model=gltf.scene;scene.add(model);status.textContent='GLB 로드 완료 · 편집 가능한 모델링 초안';draw();}catch{status.textContent='모델을 불러오지 못했어요. SVG 도면을 확인해 주세요.';}}
 document.getElementById('character').onchange=e=>load(e.target.value);document.querySelectorAll('[data-camera]').forEach(b=>b.onclick=()=>view(b.dataset.camera));new ResizeObserver(resize).observe(host);view('perspective');resize();load('naru');}
