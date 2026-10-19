import './style.css';
import { Color, Euler, HemisphereLight, PerspectiveCamera, PointLight, Scene, Vector3, WebGLRenderer } from 'three';
import { PointerLockControls } from 'three/examples/jsm/controls/PointerLockControls.js';
import { Hud } from './hud';
import { Keys, readMove } from './input';
import { loadScene } from './loader';
import { floorBelow, IDLE, Player } from './player';
import { Avatar, followCamera } from './view';

/** 場景 ID → /scenes/ 後面的網址路徑 */
function sceneBase(id: string): string {
  return id.split('/').filter(Boolean).map(encodeURIComponent).join('/');
}

async function main(): Promise<void> {
  const name = new URLSearchParams(location.search).get('scene');
  if (!name) {
    // 沒帶 ?scene= 就是管理頁（專案、段、生成模型、合併、場景清單）
    const { mountAdmin } = await import('./admin');
    mountAdmin(document.body);
    return;
  }
  const hud = new Hud(document.getElementById('hud')!);
  const renderer = new WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(innerWidth, innerHeight);
  document.body.append(renderer.domElement);
  const scene = new Scene();
  scene.background = new Color(0x202428);
  const camera = new PerspectiveCamera(75, innerWidth / innerHeight, 0.05, 500);
  camera.rotation.order = 'YXZ';

  hud.status(`載入 ${name}…`);
  // 場景 ID 是 data/projects/ 底下的相對路徑（學校/段/<段>/模型），每一段各自編碼、斜線照留
  const loaded = await loadScene(`/scenes/${sceneBase(name)}`, (m) => hud.status(m));
  scene.add(loaded.render);
  if (loaded.info.shading === 'lit') {
    // 遊戲版沒有烘進去的光影：天光＋地面反光打底，吊燈位置放點光源
    scene.add(new HemisphereLight(0xffffff, 0x8a7a66, 1.6));
    for (const p of loaded.info.lights ?? []) {
      const l = new PointLight(0xfff2e0, 4, 7, 1.5);
      l.position.set(...p);
      scene.add(l);
    }
  }

  const player = new Player(loaded.bvh);
  const avatar = new Avatar(player.radius, player.height); // 第三人稱才顯示的碰撞膠囊
  scene.add(avatar);
  let thirdPerson = false;
  const spawn = new Vector3(...loaded.info.spawn.position);
  // 出生點是第一個相機位置，相機看不到自己腳下，正下方常常沒掃到地板：沒有地板就改成飛行，不然會一直掉。
  const respawn = (): boolean => {
    player.teleport(spawn);
    camera.rotation.set(0, loaded.info.spawn.yaw, 0);
    const hasFloor = floorBelow(loaded.bvh, spawn) !== null;
    if (!hasFloor) player.fly = true;
    return hasFloor;
  };
  hud.status(respawn() ? '點畫面開始' : '點畫面開始（出生點下方沒有掃到地板，已切成飛行，F 切回走路）');

  const controls = new PointerLockControls(camera, renderer.domElement);
  renderer.domElement.addEventListener('click', () => controls.lock());
  controls.addEventListener('lock', () => hud.status(''));
  controls.addEventListener('unlock', () => hud.status('點畫面繼續'));
  const keys = new Keys(window);
  window.addEventListener('keydown', (e) => {
    if (e.repeat || e.ctrlKey || e.metaKey || e.altKey) return; // 按住不放、瀏覽器快捷鍵（Cmd+R、Cmd+C…）都不算
    if (e.code === 'KeyF') player.fly = !player.fly;
    if (e.code === 'KeyR') respawn();
    if (e.code === 'KeyH') hud.toggleHelp();
    if (e.code === 'KeyV') {
      thirdPerson = !thirdPerson;
      avatar.visible = thirdPerson;
    }
    if (e.code === 'KeyC') {
      const want = !player.crouched;
      if (player.setCrouch(want) !== want) hud.flash('上方有東西，站不起來');
    }
  });
  window.addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });

  const euler = new Euler(0, 0, 0, 'YXZ');
  const eye = new Vector3();
  let last = performance.now();
  renderer.setAnimationLoop((now) => {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    const yaw = euler.setFromQuaternion(camera.quaternion, 'YXZ').y;
    player.step(dt, controls.isLocked ? readMove(keys, yaw) : { ...IDLE, yaw });
    if (player.position.y < loaded.info.bounds.min[1] - 20) respawn();
    player.eye(eye);
    if (thirdPerson) {
      followCamera(camera, loaded.bvh, eye);
      avatar.update(player.position, player.height, player.eyeHeight, yaw);
    } else {
      camera.position.copy(eye);
    }
    renderer.render(scene, camera);
    hud.frame(now, {
      pos: player.position,
      fly: player.fly,
      triangles: renderer.info.render.triangles,
      thirdPerson,
      crouched: player.crouched,
      height: player.height,
      radius: player.radius,
    });
  });
}

main().catch((e: Error) => {
  document.body.textContent = `載入失敗：${e.message}`;
});
