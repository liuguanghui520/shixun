using System;
using System.Collections.Generic;
using UnityEngine;

namespace CarTwin.Runtime
{
    /// <summary>Attach to the root of the optional Resources/Vehicle prefab.</summary>
    [DisallowMultipleComponent]
    [AddComponentMenu("Car/Vehicle Binding")]
    public sealed class VehicleBinding : MonoBehaviour
    {
        public const string ResourcePath = "Vehicle";

        [Serializable]
        public sealed class Door
        {
            [Tooltip("门铰链节点，未绑定时跳过这扇门")]
            public Transform pivot;
            [Tooltip("相对于铰链初始局部坐标系的旋转轴")]
            public Vector3 axis = Vector3.up;
            [Range(-180,180)] public float openAngle = 64;
        }

        [Serializable]
        public sealed class Wheel
        {
            [Tooltip("轮轴中心节点，只让轮胎、轮辋随它旋转")]
            public Transform pivot;
            [Tooltip("相对于轮轴初始局部坐标系的旋转轴，反向时将轴取反")]
            public Vector3 axis = Vector3.right;
            [Tooltip("轮胎外半径，单位为米")]
            public float radius = .36f;
        }

        [Header("车门与轮轴（可选）")]
        public Door leftDoor = new Door();
        public Door rightDoor = new Door { openAngle = -64 };
        public Wheel[] wheels = Array.Empty<Wheel>();

        [Header("源材质（按引用匹配，空列表保留原材质）")]
        public Material[] paint = Array.Empty<Material>();
        public Material[] glass = Array.Empty<Material>();
        public Material[] alloy = Array.Empty<Material>();
        public Material[] headlights = Array.Empty<Material>();
        public Material[] taillights = Array.Empty<Material>();

        [Header("可选灯光（Spot 或 Point）")]
        public Light[] frontLights = Array.Empty<Light>();
        public Light[] rearLights = Array.Empty<Light>();

        enum Slot { Paint, Glass, Alloy, Headlight, Taillight }
        readonly Dictionary<Slot,Material> owned = new Dictionary<Slot,Material>();

        internal static bool TryCreate(Transform parent, out IVehicleView vehicle)
        {
            vehicle = null;
            string reason;
            try
            {
                var source = Resources.Load<GameObject>(ResourcePath);
                if (TryInstantiate(source,parent,out vehicle,out reason))
                {
                    Debug.Log("[Car] Loaded Resources/Vehicle.prefab.",parent);
                    return true;
                }
            }
            catch (Exception ex) { reason = ex.Message; }
            Debug.LogWarning("[Car] Using procedural vehicle. " + reason,parent);
            return false;
        }

        // Shared by the runtime loader and the editor's isolated, in-memory checks.
        internal static bool TryInstantiate(GameObject source,Transform parent,
                                            out IVehicleView vehicle,out string reason)
        {
            vehicle = null;
            GameObject holder = null;
            VehicleBinding copy = null;
            try
            {
                Require(parent,"Missing parent transform.");
                Require(source,"Optional Resources/Vehicle.prefab not found.");
                var binding = source.GetComponent<VehicleBinding>();
                Require(binding,"VehicleBinding must be on the prefab root.");
                var slots = binding.ValidateAndMap();

                // Keep the instance outside the live hierarchy until all slots and
                // pivot poses have been prepared. Never write to the source prefab.
                holder = new GameObject("Bound vehicle");
                holder.SetActive(false);
                holder.transform.SetParent(parent,false);
                copy = Instantiate(binding,holder.transform,false);
                copy.gameObject.SetActive(true);
                copy.ReplaceSlots(slots);
                var adapter = new View(copy);
                holder.SetActive(true);
                vehicle = adapter;
                reason = null;
                return true;
            }
            catch (Exception ex)
            {
                if (copy) copy.ReleaseMaterials();
                if (holder)
                {
                    holder.SetActive(false);
                    holder.transform.SetParent(null,false);
                    DisposeObject(holder);
                }
                reason = ex.Message;
                return false;
            }
        }

        public bool ValidateBinding(out string reason)
        {
            try { ValidateAndMap(); reason = null; return true; }
            catch (Exception ex) { reason = ex.Message; return false; }
        }

        static void Require(bool valid,string reason)
        {
            if (!valid) throw new InvalidOperationException(reason);
        }

        static bool Finite(float x) => !float.IsNaN(x) && !float.IsInfinity(x);

        Dictionary<Material,Slot> ValidateAndMap()
        {
            Require(enabled,"VehicleBinding is disabled.");
            Require(GetComponentsInChildren<VehicleBinding>(true).Length == 1,
                    "Use a single VehicleBinding on the prefab root.");
            var used = new HashSet<Transform>();
            var lights = new HashSet<Light>();
            var slots = new Dictionary<Material,Slot>();

            CheckDoor(leftDoor,"Left Door");
            CheckDoor(rightDoor,"Right Door");
            if (wheels != null)
            {
                for (int i=0; i<wheels.Length; i++)
                {
                    Wheel w = wheels[i];
                    string label = "Wheels[" + i + "]";
                    Require(w != null && w.pivot,label + " needs a pivot or must be removed.");
                    CheckPivot(w.pivot,w.axis,label);
                    Require(Finite(w.radius) && w.radius > 0,label + " radius must be finite and positive (metres).");
                }
            }
            CheckLights(frontLights,"Front Lights");
            CheckLights(rearLights,"Rear Lights");
            Map(paint,Slot.Paint);
            Map(glass,Slot.Glass);
            Map(alloy,Slot.Alloy);
            Map(headlights,Slot.Headlight);
            Map(taillights,Slot.Taillight);

            bool visible = false;
            var found = new HashSet<Material>();
            foreach (var renderer in GetComponentsInChildren<Renderer>(true))
            {
                Mesh mesh = null;
                if (renderer is MeshRenderer && renderer.TryGetComponent<MeshFilter>(out var filter))
                    mesh = filter.sharedMesh;
                else if (renderer is SkinnedMeshRenderer skinned) mesh = skinned.sharedMesh;
                if (!mesh || mesh.vertexCount == 0 || mesh.subMeshCount == 0) continue;
                bool active = renderer.enabled && !renderer.forceRenderingOff && ActiveBelowRoot(renderer.transform);
                var materials = renderer.sharedMaterials;
                if (active) Require(materials.Length > 0,renderer.name + " has no materials.");
                foreach (var material in materials)
                {
                    if (active) Require(material,renderer.name + " has a missing material slot.");
                    if (material) found.Add(material);
                }
                visible |= active;
            }
            Require(visible,"No active mesh with a material was found under the prefab root.");
            foreach (var item in slots)
                Require(found.Contains(item.Key),item.Value + " source is not assigned to a mesh: " + item.Key.name);
            return slots;

            void CheckDoor(Door door,string label)
            {
                if (door == null || !door.pivot) return;
                CheckPivot(door.pivot,door.axis,label);
                Require(Finite(door.openAngle) && Mathf.Abs(door.openAngle) <= 180 && door.openAngle != 0,
                        label + " open angle must be nonzero and within -180..180 degrees.");
            }
            void CheckPivot(Transform pivot,Vector3 axis,string label)
            {
                Require(pivot != transform && pivot.IsChildOf(transform),label + " pivot must be a child of the prefab.");
                Require(Finite(axis.sqrMagnitude) && axis.sqrMagnitude > 1e-8f,label + " needs a finite nonzero axis.");
                foreach (var p in used)
                    Require(p != pivot && !p.IsChildOf(pivot) && !pivot.IsChildOf(p),
                            label + " pivot is reused or nested under another driven pivot.");
                used.Add(pivot);
            }
            void CheckLights(Light[] list,string label)
            {
                if (list == null) return;
                for (int i=0; i<list.Length; i++)
                {
                    var l = list[i];
                    string field = label + "[" + i + "]";
                    Require(l && l.transform.IsChildOf(transform),field + " must reference an in-prefab light.");
                    Require(l.type == LightType.Spot || l.type == LightType.Point,field + " must be a Spot or Point light.");
                    Require(lights.Add(l),field + " is bound more than once.");
                }
            }
            void Map(Material[] sources,Slot slot)
            {
                if (sources == null) return;
                for (int i=0; i<sources.Length; i++)
                {
                    Material source = sources[i];
                    Require(source,slot + "[" + i + "] is missing.");
                    Require(!slots.TryGetValue(source,out var previous) || previous == slot,
                            source.name + " is assigned to two different material roles.");
                    slots[source] = slot;
                }
            }
        }

        bool ActiveBelowRoot(Transform child)
        {
            // Prefab assets have no active scene, so activeInHierarchy is not suitable.
            for (var p=child; p && p!=transform; p=p.parent)
                if (!p.gameObject.activeSelf) return false;
            return true;
        }

        void ReplaceSlots(Dictionary<Material,Slot> slots)
        {
            if (slots.Count == 0) return;
            foreach (var renderer in GetComponentsInChildren<Renderer>(true))
            {
                if (!(renderer is MeshRenderer) && !(renderer is SkinnedMeshRenderer)) continue;
                var materials = renderer.sharedMaterials;
                bool changed = false;
                for (int i=0; i<materials.Length; i++)
                {
                    if (!materials[i] || !slots.TryGetValue(materials[i],out var role)) continue;
                    if (!owned.TryGetValue(role,out var replacement))
                    {
                        switch (role)
                        {
                            case Slot.Paint: replacement=VehicleFinish.Paint(); break;
                            case Slot.Glass: replacement=VehicleFinish.Glass(); break;
                            case Slot.Alloy: replacement=VehicleFinish.Alloy(); break;
                            case Slot.Headlight: replacement=VehicleFinish.Instance("Light_Head_Off"); break;
                            default: replacement=VehicleFinish.Instance("Light_Tail_Off"); break;
                        }
                        owned.Add(role,replacement);
                    }
                    materials[i] = replacement;
                    changed = true;
                }
                if (changed) renderer.sharedMaterials = materials;
            }
        }

        static void DisposeObject(UnityEngine.Object obj)
        {
            if (!obj) return;
            if (Application.isPlaying) Destroy(obj);
            else DestroyImmediate(obj);
        }

        void ReleaseMaterials()
        {
            foreach (var m in owned.Values) DisposeObject(m);
            owned.Clear();
        }

        void OnDestroy() => ReleaseMaterials();

        sealed class View : IVehicleView
        {
            readonly VehicleBinding owner;
            readonly Quaternion leftRest, rightRest;
            readonly Quaternion[] wheelRest;
            readonly double[] roll;
            float left, right;

            internal View(VehicleBinding binding)
            {
                owner = binding;
                leftRest = binding.leftDoor?.pivot ? binding.leftDoor.pivot.localRotation : Quaternion.identity;
                rightRest = binding.rightDoor?.pivot ? binding.rightDoor.pivot.localRotation : Quaternion.identity;
                int count = binding.wheels?.Length ?? 0;
                wheelRest = new Quaternion[count];
                roll = new double[count];
                for (int i=0; i<count; i++) wheelRest[i] = binding.wheels[i].pivot.localRotation;
            }

            public void Apply(Telemetry state)
            {
                if (!owner || state == null) return;
                if (owner.owned.TryGetValue(Slot.Paint,out var paintMaterial))
                    VehicleFinish.Tint(paintMaterial,state.vehicleId);
                owner.owned.TryGetValue(Slot.Headlight,out var head);
                owner.owned.TryGetValue(Slot.Taillight,out var tail);
                VehicleFinish.SetLights(head,tail,state);
                Toggle(owner.frontLights,state.headlight);
                Toggle(owner.rearLights,state.headlight || state.engine);
            }

            static void Toggle(Light[] lights,bool on)
            {
                if (lights == null) return;
                foreach (var light in lights) if (light) light.enabled=on;
            }

            public void Animate(Telemetry state,float delta)
            {
                if (!owner || state == null || !Finite(delta) || delta <= 0) return;
                MoveDoor(owner.leftDoor,leftRest,state.leftDoor,delta,ref left);
                MoveDoor(owner.rightDoor,rightRest,state.rightDoor,delta,ref right);
                if (!state.online || !Finite(state.speed) || state.speed <= 0) return;
                double distance = state.speed/3.6 * delta;
                for (int i=0; i<roll.Length; i++)
                {
                    Wheel w = owner.wheels[i];
                    if (!w.pivot) continue;
                    roll[i] = (roll[i]+distance/w.radius*(180/Math.PI)) % 360;
                    w.pivot.localRotation = wheelRest[i]*Quaternion.AngleAxis((float)roll[i],w.axis.normalized);
                }
            }

            static void MoveDoor(Door door,Quaternion rest,bool open,float delta,ref float progress)
            {
                if (door == null || !door.pivot) return;
                float next = Mathf.MoveTowards(progress,open ? 1 : 0,delta*1.58f);
                if (next == progress) return;
                progress = next;
                float degrees = Mathf.SmoothStep(0,door.openAngle,progress);
                door.pivot.localRotation = rest*Quaternion.AngleAxis(degrees,door.axis.normalized);
            }
        }
    }
}
