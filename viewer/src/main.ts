import './style.css';
import {
  BufferGeometry,
  Color,
  DoubleSide,
  Euler,
  Group,
  HemisphereLight,
  LineBasicMaterial,
  LineLoop,
  PerspectiveCamera,
  PointLight,
  Ray,
  Scene,
  Vector3,
  WebGLRenderer,
} from 'three';
import { PointerLockControls } from 'three/examples/jsm/controls/PointerLockControls.js';
import { type FitItem, footprint, type GameFit, gameOf, itemLabel, nearestItem, parseFit, scanSourceId, toRoom, toWorld } from './game';
import { GamePanel } from './gamepanel';
import { Hud } from './hud';
import { Keys, readMove } from './input';
import { type LoadedScene, loadScene } from './loader';
import { floorBelow, IDLE, Player } from './player';
import { Avatar, followCamera } from './view';

/** 場景 ID → /scenes/ 後面的網址路徑 */
function sceneBase(id: string): string {
  return id.split('/').filter(Boolean).map(encodeURIComponent).join('/');
}

/** 一個載入好的場景：網格、碰撞、燈（lit 才有）都掛在 root 底下，切換時整包換掉 */
interface World {
  loaded: LoadedScene;
  root: Group;
}

function makeWorld(loaded: LoadedScene): World {
  const root = new Group();
  root.add(loaded.render);
  if (loaded.info.shading === 'lit') {
    // 遊戲版沒有烘進去的光影：天光＋地面反光打底，吊燈位置放點光源
    root.add(new HemisphereLight(0xffffff, 0x8a7a66, 1.0));
    for (const p of loaded.info.lights ?? []) {
      const l = new PointLight(0xfff2e0, 4, 7, 1.5);
      l.position.set(...p);
      root.add(l);
    }
  }
  return { loaded, root };
}

/** 遊戲版的 instances.fit.json（在 模型/ 的上一層）；讀不到（建置中、舊的）回 null，不擋載入 */
async function loadFit(project: string, name: string): Promise<GameFit | null> {
  try {
    const res = await fetch(`/scenes/${sceneBase(`${project}/遊戲版/${name}`)}/instances.fit.json`);
    return res.ok ? parseFit(await res.json()) : null;
  } catch {
    return null;
  }
}

async function exists(id: string): Promise<boolean> {
  try {
    return (await fetch(`/scenes/${sceneBase(id)}/scene.json`)).ok;
  } catch {
    return false;
  }
}

/** 點到的家具的佔地框（畫在地板上、不被擋住） */
function outline(it: FitItem, yawDeg: number, y: number): LineLoop {
  const pts = footprint(it).map(([u, v]) => {
    const [x, z] = toWorld(u, v, yawDeg);
    return new Vector3(x, y, z);
  });
  const line = new LineLoop(new BufferGeometry().setFromPoints(pts), new LineBasicMaterial({ color: 0xffd23f, depthTest: false }));
  line.renderOrder = 1;
  return line;
}

async function main(): Promise<void> {
  const name = new URLSearchParams(location.search).get('scene');
  if (!name) {
    // 沒帶 ?scene= 就是管理頁（專案、段、生成模型、合併、場景、遊戲版清單）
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
  const first = makeWorld(await loadScene(`/scenes/${sceneBase(name)}`, (m) => hud.status(m)));
  let world = first;
  scene.add(world.root);

  // 遊戲版（<專案>/遊戲版/<名>/模型）：家具清單面板；有對應的掃描模型就能切換（同一套座標，位置、視角直接沿用）
  const game = gameOf(name);
  const fit = game ? await loadFit(game.project, game.name) : null;
  const scanId = game ? scanSourceId(game.project, first.loaded.info.source, fit?.segment) : null;
  const canSwitch = scanId !== null && (await exists(scanId));
  const worlds = new Map<string, Promise<World>>([[name, Promise.resolve(first)]]);
  let showingScan = false;
  let switching = false;
  let panel: GamePanel | null = null;
  let marker: LineLoop | null = null;

  let player = new Player(world.loaded.bvh);
  const avatar = new Avatar(player.radius, player.height); // 第三人稱才顯示的碰撞膠囊
  scene.add(avatar);
  let thirdPerson = false;
  // 出生點一律用一開始那個場景的（遊戲版的出生點在地板上方）；切換場景不會回出生點
  const spawn = new Vector3(...first.loaded.info.spawn.position);
  // 出生點是第一個相機位置，相機看不到自己腳下，正下方常常沒掃到地板：沒有地板就改成飛行，不然會一直掉。
  const respawn = (): boolean => {
    player.teleport(spawn);
    camera.rotation.set(0, first.loaded.info.spawn.yaw, 0);
    const hasFloor = floorBelow(world.loaded.bvh, spawn) !== null;
    if (!hasFloor) player.fly = true;
    return hasFloor;
  };
  hud.status(respawn() ? '點畫面開始' : '點畫面開始（出生點下方沒有掃到地板，已切成飛行，F 切回走路）');

  /** 換場景：留在原地（同一套座標），飛行、蹲下照舊；第一次切到掃描版才載入，之後兩邊都留著，來回切不用再等 */
  const switchVersion = async (): Promise<void> => {
    if (!scanId || switching) return;
    const id = showingScan ? name : scanId;
    switching = true;
    panel?.setMode(showingScan, true);
    hud.flash(showingScan ? '切回遊戲版…' : '載入掃描版…', 60_000);
    let next: World;
    try {
      let p = worlds.get(id);
      if (!p) {
        p = loadScene(`/scenes/${sceneBase(id)}`, (m) => hud.flash(m, 60_000)).then(makeWorld);
        worlds.set(id, p);
      }
      next = await p;
    } catch (e) {
      worlds.delete(id);
      switching = false;
      panel?.setMode(showingScan);
      hud.flash(`載入失敗：${(e as Error).message}`, 4000);
      return;
    }
    scene.remove(world.root);
    scene.add(next.root);
    world = next;
    const moved = new Player(world.loaded.bvh);
    moved.teleport(player.position);
    moved.fly = player.fly;
    if (player.crouched) moved.setCrouch(true);
    player = moved;
    showingScan = !showingScan;
    switching = false;
    panel?.setMode(showingScan);
    hud.flash(showingScan ? '掃描版' : '遊戲版');
  };

  if (game) {
    panel = new GamePanel(document.body, { name: game.name, fit, onSwitch: canSwitch ? () => void switchVersion() : undefined });
    hud.addHelp(...[canSwitch ? 'G 切換遊戲版／掃描版（同位置、同視角）' : '', fit ? 'I 家具清單｜對準家具點一下看判斷依據' : ''].filter(Boolean));
    if (typeof fit?.yawDeg === 'number') document.body.classList.add('crosshair');
  }

  /** 準星對到的地方 → 最近的家具（只看平面，見 nearestItem），顯示依據並在地板畫出佔地框 */
  const ray = new Ray();
  const inspect = (): void => {
    if (!fit || fit.yawDeg === null || !panel) return;
    camera.getWorldPosition(ray.origin);
    camera.getWorldDirection(ray.direction);
    const hit = world.loaded.bvh.raycastFirst(ray, DoubleSide);
    if (marker) {
      scene.remove(marker);
      marker.geometry.dispose();
      marker = null;
    }
    const it = hit && hit.distance < 30 ? nearestItem(fit.items, ...toRoom(hit.point.x, hit.point.z, fit.yawDeg)) : null;
    panel.select(it);
    if (!it) return hud.flash('那裡沒有清單上的家具');
    marker = outline(it, fit.yawDeg, (fit.floorY ?? hit!.point.y) + 0.02);
    scene.add(marker);
    hud.flash(`${itemLabel(it)}${it.sure ? '' : '（推測）'}`);
  };

  const controls = new PointerLockControls(camera, renderer.domElement);
  renderer.domElement.addEventListener('click', () => {
    if (controls.isLocked) inspect();
    else controls.lock();
  });
  controls.addEventListener('lock', () => {
    hud.status('');
    document.body.classList.add('locked');
  });
  controls.addEventListener('unlock', () => {
    hud.status('點畫面繼續');
    document.body.classList.remove('locked');
  });
  const keys = new Keys(window);
  window.addEventListener('keydown', (e) => {
    if (e.repeat || e.ctrlKey || e.metaKey || e.altKey) return; // 按住不放、瀏覽器快捷鍵（Cmd+R、Cmd+C…）都不算
    if (e.code === 'KeyF') player.fly = !player.fly;
    if (e.code === 'KeyR') respawn();
    if (e.code === 'KeyH') hud.toggleHelp();
    if (e.code === 'KeyG' && canSwitch) void switchVersion();
    if (e.code === 'KeyI') panel?.toggle();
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
    if (player.position.y < world.loaded.info.bounds.min[1] - 20) respawn();
    player.eye(eye);
    if (thirdPerson) {
      followCamera(camera, world.loaded.bvh, eye);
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
      version: game ? (showingScan ? '掃描版' : '遊戲版') : undefined,
    });
  });
}

main().catch((e: Error) => {
  document.body.textContent = `載入失敗：${e.message}`;
});
