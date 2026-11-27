import {
  BufferGeometry,
  DoubleSide,
  Euler,
  Group,
  LineBasicMaterial,
  LineLoop,
  PerspectiveCamera,
  Ray,
  Scene,
  Vector3,
} from 'three';
import { PointerLockControls } from 'three/examples/jsm/controls/PointerLockControls.js';
import { type FitItem, footprint, type GameFit, gameOf, itemLabel, nearbyItems, nearestItem, parseFit, scanSourceId, toRoom, toWorld } from './game';
import { GamePanel } from './gamepanel';
import { Hud } from './hud';
import { Keys, readMove } from './input';
import { makeRenderer, sceneLights, setBackground } from './lights';
import { type LoadedScene, loadScene } from './loader';
import { addNote, ask, disposePin, fetchNotes, type Note, NotesPanel, pin, pinFor, STATUS_COLOR, snapshot, updateNote } from './notes';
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
  root.add(loaded.render, ...sceneLights(loaded.info));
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
    // 沒帶 ?scene= 就是管理頁（React，見 src/app/）
    const { mountAdmin } = await import('./app/mount');
    const host = document.createElement('div');
    host.id = 'root';
    host.style.height = '100%';
    document.body.append(host);
    mountAdmin(host);
    return;
  }
  // 檢視器專用的全域樣式（深色、不捲動）；放這裡才不會蓋到管理頁
  await import('./style.css');
  const hud = new Hud(document.getElementById('hud')!);
  const renderer = makeRenderer();
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(innerWidth, innerHeight);
  document.body.append(renderer.domElement);
  const scene = new Scene();
  setBackground(scene);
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

  // 回報（插旗）：旗子掛在 scene 底下（不跟著 world 換），遊戲版、掃描版都看得到
  const gameBase = game ? `/scenes/${sceneBase(`${game.project}/遊戲版/${game.name}`)}` : '';
  const pins = new Group();
  scene.add(pins);
  let notes: Note[] = [];
  let notesPanel: NotesPanel | null = null;
  const showNotes = (list: Note[]): void => {
    notes = list;
    for (const p of pins.children) disposePin(p);
    pins.clear();
    for (const n of notes) {
      const p = pinFor(n);
      if (p) pins.add(p);
    }
    notesPanel?.render(notes);
  };
  /** 跳到插旗時的視角：切成飛行（插旗時可能在半空、第三人稱），眼睛放在當時的相機位置 */
  const goTo = (n: Note): void => {
    const [x, y, z] = n.camera.position;
    player.fly = true;
    player.teleport(new Vector3(x, y - player.eyeHeight, z));
    camera.quaternion.fromArray(n.camera.quaternion);
    thirdPerson = false;
    avatar.visible = false;
    hud.flash(`#${n.id} 插旗時的視角${n.version === (showingScan ? '掃描版' : '遊戲版') ? '' : `（當時是${n.version}）`}；已切成飛行，F 切回走路`, 3000);
  };
  const act = async (n: Note, action: 'done' | 'reopen' | 'reply' | 'delete'): Promise<void> => {
    let text: string | null = null;
    if (action === 'reopen' || action === 'reply') {
      text = await ask({
        title: action === 'reopen' ? `#${n.id} 還沒好：哪裡還不對？` : `#${n.id} 補充說明`,
        placeholder: action === 'reopen' ? '例如：桌子對了，但椅子還是少一張' : '',
        submit: '送出',
      });
      if (text === null) return;
    }
    try {
      await updateNote({ project: game!.project, game: game!.name, id: n.id, action, text });
      showNotes(await fetchNotes(gameBase));
      hud.flash({ done: `#${n.id} 確認修好`, reopen: `#${n.id} 改回待處理`, reply: `#${n.id} 已補充`, delete: `#${n.id} 已刪除` }[action]);
    } catch (e) {
      hud.flash(`沒存到：${(e as Error).message}`, 4000);
    }
  };

  if (game) {
    panel = new GamePanel(document.body, { name: game.name, fit, onSwitch: canSwitch ? () => void switchVersion() : undefined });
    notesPanel = new NotesPanel(panel.root, { base: gameBase, goTo, act });
    hud.addHelp(
      ...[canSwitch ? 'G 切換遊戲版／掃描版（同位置、同視角）' : '', fit ? 'I 家具清單｜對準家具點一下看判斷依據' : '', 'M 對準有問題的地方插旗回報｜N 回報清單'].filter(Boolean),
    );
    document.body.classList.add('crosshair');
    showNotes(await fetchNotes(gameBase));
    const want = Number(new URLSearchParams(location.search).get('note'));
    const n = notes.find((x) => x.id === want);
    if (n) goTo(n);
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

  /** 插旗：準星打到的點放一面暫時的旗、截圖，放開滑鼠讓使用者寫這裡怎麼了；送出才存（連同視角、打到的點、附近的家具） */
  let marking = false;
  const mark = async (): Promise<void> => {
    if (!game || marking) return;
    marking = true;
    camera.getWorldPosition(ray.origin);
    camera.getWorldDirection(ray.direction);
    const raw = world.loaded.bvh.raycastFirst(ray, DoubleSide);
    const hit = raw && raw.distance < 30 ? raw : null;
    const normal = new Vector3(0, 1, 0);
    if (hit?.face) {
      normal.copy(hit.face.normal);
      if (normal.dot(ray.direction) > 0) normal.negate(); // 朝向相機那一面
    }
    const room = hit && typeof fit?.yawDeg === 'number' ? toRoom(hit.point.x, hit.point.z, fit.yawDeg) : null;
    const near = room && fit ? nearbyItems(fit.items, ...room) : [];
    const height = hit && typeof fit?.floorY === 'number' ? hit.point.y - fit.floorY : null;
    const temp = hit ? pin('?', STATUS_COLOR.open) : null;
    if (temp && hit) {
      temp.position.copy(hit.point).addScaledVector(normal, 0.08);
      scene.add(temp);
    }
    renderer.render(scene, camera);
    const image = snapshot(renderer.domElement);
    controls.unlock();
    const info = [
      hit ? `準星打到 ${hit.distance.toFixed(1)} m 外${height !== null ? `、離地 ${height.toFixed(2)} m` : ''}` : '準星沒打到東西（只記下視角）',
      near.length ? `附近：${near.map((x) => itemLabel(x.item)).join('、')}` : '',
    ]
      .filter(Boolean)
      .join('\n');
    const text = await ask({
      title: `回報第 ${Math.max(0, ...notes.map((n) => n.id)) + 1} 則：這裡怎麼了？`,
      image,
      info,
      placeholder: '例如：這張桌子太長、應該到柱子就停；這面牆是玻璃不是白牆',
      submit: '存',
    });
    if (temp) {
      scene.remove(temp);
      disposePin(temp);
    }
    if (text) {
      try {
        const n = await addNote({
          project: game.project,
          game: game.name,
          text,
          version: showingScan ? '掃描版' : '遊戲版',
          camera: { position: camera.position.toArray(), quaternion: camera.quaternion.toArray(), fov: camera.fov, aspect: camera.aspect },
          hit: hit && { point: hit.point.toArray(), normal: normal.toArray(), room, height },
          items: near.map((x) => ({ id: x.item.id, label: itemLabel(x.item), dist: x.dist })),
          image,
        });
        showNotes([...notes, n]);
        hud.flash(`已存回報 #${n.id}，點畫面繼續`, 2500);
      } catch (e) {
        hud.flash(`沒存到：${(e as Error).message}`, 4000);
      }
    }
    marking = false;
  };

  const controls = new PointerLockControls(camera, renderer.domElement);
  renderer.domElement.addEventListener('click', () => {
    if (controls.isLocked) inspect();
    else controls.lock();
  });
  // 遊戲版縮圖：走了 5 秒以上、第一次放開滑鼠時，截當下的畫面（使用者自己停下來看的角度，比出生點好看）。
  // 每次進來最多截一次；要在 render 同一個 frame 內截，所以只設旗標，由 render loop 截。
  let thumbDue = false;
  let thumbTaken = false;
  let lockedAt = 0;
  controls.addEventListener('lock', () => {
    lockedAt = performance.now();
    hud.status('');
    document.body.classList.add('locked');
  });
  controls.addEventListener('unlock', () => {
    if (game && !thumbTaken && performance.now() - lockedAt >= 5000) thumbDue = thumbTaken = true;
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
    if (e.code === 'KeyN') notesPanel?.toggle();
    if (e.code === 'KeyM' && controls.isLocked) void mark();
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
    if (thumbDue && game) {
      thumbDue = false;
      try {
        const image = snapshot(renderer.domElement, 960);
        void fetch('/api/thumb', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ project: game.project, game: game.name, image }) }).catch(() => {});
      } catch {
        /* 同上 */
      }
    }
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
