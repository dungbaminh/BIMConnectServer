import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { Mapping } from "./api";

export interface ViewerItem {
  modelId: string;
  glbUrl: string;
  mapping: Mapping;
}

interface ViewerProps {
  items: ViewerItem[];
  selectedKey: string | null;
  onSelect: (key: string) => void;
}

interface MaterialState {
  material: THREE.MeshStandardMaterial;
  emissive: THREE.Color;
  emissiveIntensity: number;
}

interface LoadedItem {
  item: ViewerItem;
  scene: THREE.Object3D;
  objects: Map<string, THREE.Object3D>;
}

function keyFor(modelId: string, globalId: string): string {
  return `${modelId}:${globalId}`;
}

export function Viewer({ items, selectedKey, onSelect }: ViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const loadedRef = useRef<LoadedItem[]>([]);
  const objectEntriesRef = useRef<Map<THREE.Object3D, LoadedItem>>(new Map());
  const highlightedRef = useRef<{ materials: MaterialState[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0b1220);

    const camera = new THREE.PerspectiveCamera(
      45,
      container.clientWidth / Math.max(container.clientHeight, 1),
      0.1,
      10000,
    );
    camera.position.set(6, 6, 10);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(container.clientWidth, container.clientHeight);
    container.appendChild(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;

    scene.add(new THREE.HemisphereLight(0xffffff, 0x334455, 1.6));
    const key = new THREE.DirectionalLight(0xffffff, 2.2);
    key.position.set(8, 12, 8);
    scene.add(key);

    const loader = new GLTFLoader();
    let cancelled = false;
    let entries: LoadedItem[] = [];

    async function loadAll() {
      const results = await Promise.allSettled(
        items.map(async (item) => {
          const gltf = await loader.loadAsync(item.glbUrl);
          const objects = new Map<string, THREE.Object3D>();
          gltf.scene.traverse((object) => {
            if (object.name) objects.set(object.name, object);
          });
          scene.add(gltf.scene);
          return { item, scene: gltf.scene, objects };
        }),
      );
      if (cancelled) return;
      entries = results
        .filter((result) => result.status === "fulfilled")
        .map((result) => result.value);
      loadedRef.current = entries;
      objectEntriesRef.current = new Map();
      for (const entry of entries) {
        for (const object of entry.objects.values()) {
          objectEntriesRef.current.set(object, entry);
        }
      }

      if (entries.length === 0) {
        setError("Không tải được mô hình nào. Kiểm tra quyền truy cập và file GLB.");
        return;
      }
      const failures = results.filter((result) => result.status === "rejected");
      if (failures.length > 0) {
        setError(`Không tải được ${failures.length} mô hình; đang hiển thị phần còn lại.`);
      } else {
        setError(null);
      }

      const box = new THREE.Box3();
      for (const entry of entries) box.expandByObject(entry.scene);
      if (box.isEmpty()) return;
      const size = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      const maxSize = Math.max(size.x, size.y, size.z) || 1;
      const distance = maxSize * 2.8;
      camera.position.set(center.x + distance * 0.6, center.y + distance * 0.8, center.z + distance);
      camera.near = maxSize / 100;
      camera.far = maxSize * 100;
      camera.updateProjectionMatrix();
      controls.target.copy(center);
      controls.update();
    }

    void loadAll();

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();

    const handlePointer = (event: PointerEvent) => {
      const canvas = renderer.domElement;
      const rect = canvas.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(scene.children, true);
      if (hits.length === 0) return;
      let object: THREE.Object3D | null = hits[0].object;
      while (object && !objectEntriesRef.current.has(object)) {
        object = object.parent;
      }
      if (!object) return;
      const entry = objectEntriesRef.current.get(object);
      if (!entry) return;
      const meta = entry.item.mapping.elements.find((item) => item.node === object.name);
      if (meta) onSelect(keyFor(entry.item.modelId, meta.global_id));
    };

    renderer.domElement.addEventListener("pointerdown", handlePointer);

    const resize = () => {
      const width = container.clientWidth;
      const height = container.clientHeight;
      if (!width || !height) return;
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      renderer.setSize(width, height);
    };
    const observer = new ResizeObserver(resize);
    observer.observe(container);

    let frame = 0;
    const animate = () => {
      frame = requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelled = true;
      cancelAnimationFrame(frame);
      observer.disconnect();
      renderer.domElement.removeEventListener("pointerdown", handlePointer);
      controls.dispose();
      renderer.dispose();
      entries.forEach((entry) => {
        entry.scene.traverse((object) => {
          if (!(object instanceof THREE.Mesh)) return;
          object.geometry.dispose();
          const materials = Array.isArray(object.material)
            ? object.material
            : [object.material];
          materials.forEach((material) => material.dispose());
        });
        scene.remove(entry.scene);
      });
      loadedRef.current = [];
      objectEntriesRef.current.clear();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [items]);

  useEffect(() => {
    const previous = highlightedRef.current;
    if (previous) {
      previous.materials.forEach((item) => {
        item.material.emissive.copy(item.emissive);
        item.material.emissiveIntensity = item.emissiveIntensity;
      });
      highlightedRef.current = null;
    }

    if (!selectedKey) return;
    const separator = selectedKey.indexOf(":");
    if (separator < 0) return;
    const modelId = selectedKey.slice(0, separator);
    const globalId = selectedKey.slice(separator + 1);
    const materials: MaterialState[] = [];
    for (const entry of loadedRef.current) {
      if (entry.item.modelId !== modelId) continue;
      for (const object of entry.objects.values()) {
        const meta = entry.item.mapping.elements.find((item) => item.node === object.name);
        if (meta?.global_id !== globalId) continue;
        object.traverse((target) => {
          if (!(target instanceof THREE.Mesh)) return;
          const list = Array.isArray(target.material) ? target.material : [target.material];
          list.forEach((material) => {
            if (!(material instanceof THREE.MeshStandardMaterial)) return;
            materials.push({
              material,
              emissive: material.emissive.clone(),
              emissiveIntensity: material.emissiveIntensity,
            });
            material.emissive.setHex(0xff9f1c);
            material.emissiveIntensity = 1.2;
          });
        });
      }
    }
    if (materials.length > 0) {
      highlightedRef.current = { materials };
    }
  }, [selectedKey, items]);

  return (
    <div className="viewer">
      <div ref={containerRef} className="viewer-canvas" />
      {error && <div className="viewer-error">{error}</div>}
      <div className="viewer-hint">Kéo để xoay · Cuộn để zoom · Nhấp vào cấu kiện để xem thuộc tính</div>
    </div>
  );
}