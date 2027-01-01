using System;
using System.Reflection;
using CarTwin.Runtime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;

[CustomEditor(typeof(VehicleBinding))]
public sealed class VehicleBindingEditor : Editor
{
    string result;
    MessageType severity;

    public override void OnInspectorGUI()
    {
        if (DrawDefaultInspector()) result=null;
        EditorGUILayout.Space();
        EditorGUILayout.HelpBox("将组件放在 Assets/Resources/Vehicle.prefab 根节点。门和轮轴使用初始局部坐标系，半径单位为米。",MessageType.Info);
        if (GUILayout.Button("检查当前绑定"))
        {
            bool ok=((VehicleBinding)target).ValidateBinding(out var reason);
            result=ok ? "当前绑定有效。保存 Prefab 后可从 Car 菜单复查加载路径。" : reason;
            severity=ok ? MessageType.Info : MessageType.Error;
        }
        if (!string.IsNullOrEmpty(result)) EditorGUILayout.HelpBox(result,severity);
    }

    [MenuItem("Car/Vehicle/Validate Prefab")]
    public static void ValidatePrefab()
    {
        GameObject prefab=Resources.Load<GameObject>(VehicleBinding.ResourcePath);
        Check(prefab,"Missing optional Assets/Resources/Vehicle.prefab. Runtime will use the procedural vehicle.");
        var binding=prefab.GetComponent<VehicleBinding>();
        Check(binding,"Place VehicleBinding on the Vehicle prefab root.");
        Check(binding.ValidateBinding(out var reason),reason);
        Debug.Log("[VehicleBinding] Validated " + AssetDatabase.GetAssetPath(prefab),prefab);
    }

    // No AssetDatabase writes, prefab saves, edit-mode updates or automatic hooks.
    // Use -executeMethod VehicleBindingEditor.RunChecks with -batchmode -quit.
    [MenuItem("Car/Vehicle/Run Checks")]
    public static void RunChecks()
    {
        Check(!EditorApplication.isPlayingOrWillChangePlaymode,"Run the checks outside play mode.");
        if (Resources.Load<GameObject>(VehicleBinding.ResourcePath)) ValidatePrefab();
        else Debug.Log("[VehicleBinding] No optional vehicle installed. Procedural fallback is expected.");

        var scene=EditorSceneManager.NewPreviewScene();
        Material original=null;
        try
        {
            var source=Temporary("Input",scene);
            var output=Temporary("Output",scene).transform;
            var binding=source.AddComponent<VehicleBinding>();
            Reject(null,output,"missing prefab");
            Reject(source,output,"empty binding");
            var shader=Shader.Find("Universal Render Pipeline/Lit");
            Check(shader,"URP/Lit is required for the material checks.");
            original=new Material(shader) { hideFlags=HideFlags.HideAndDontSave };
            var originalColor=original.GetColor("_BaseColor");
            var cube=Resources.GetBuiltinResource<Mesh>("Cube.fbx");
            Check(cube,"Built-in cube mesh not available.");
            var body=AddMesh(source,cube,original);
            Check(binding.ValidateBinding(out var reason),"Body-only prefab: " + reason);

            var door=Temporary("Door",scene,source.transform).transform;
            var wheel=Temporary("Wheel",scene,source.transform).transform;
            AddMesh(door.gameObject,cube,original);
            var beam=Temporary("Beam",scene,source.transform).AddComponent<Light>();
            beam.type=LightType.Spot;
            beam.enabled=false;
            var rest=Quaternion.Euler(12,24,-8);
            door.localRotation=wheel.localRotation=rest;
            binding.leftDoor.pivot=door;
            binding.wheels=new[] { new VehicleBinding.Wheel { pivot=wheel,radius=1 } };
            binding.paint=new[] { original };
            binding.frontLights=new[] { beam };

            binding.wheels[0].radius=0;
            Reject(source,output,"zero radius");
            binding.wheels[0].radius=float.NaN;
            Reject(source,output,"non-finite radius");
            binding.wheels[0].radius=1;
            binding.wheels[0].axis=Vector3.zero;
            Reject(source,output,"zero axis");
            binding.wheels[0].axis=Vector3.right;
            binding.rightDoor.pivot=door;
            Reject(source,output,"shared pivot");
            binding.rightDoor.pivot=output;
            Reject(source,output,"external pivot");
            binding.rightDoor.pivot=null;
            binding.glass=new[] { original };
            Reject(source,output,"conflicting source materials");
            binding.glass=Array.Empty<Material>();
            Check(binding.ValidateBinding(out reason),reason);

            object view=Create(source,output,out reason);
            Check(view!=null,reason);
            var copy=output.GetComponentInChildren<VehicleBinding>(true);
            Check(copy && copy!=binding,"The source prefab was not cloned.");
            var paint=copy.GetComponent<MeshRenderer>().sharedMaterial;
            try
            {
                Check(paint && paint!=original,"Paint slot did not receive a new material.");
                Check(copy.leftDoor.pivot.GetComponent<MeshRenderer>().sharedMaterial==paint,
                      "Slots with the same role did not share an instance.");
                Step(view,true,true);
                Check(copy.frontLights[0].enabled && !beam.enabled,"Light state leaked to source.");
                CheckRotation(copy.leftDoor.pivot,rest*Quaternion.AngleAxis(64,Vector3.up),"Door opening");
                var rolling=rest*Quaternion.AngleAxis(Mathf.Rad2Deg,Vector3.right);
                CheckRotation(copy.wheels[0].pivot,rolling,"Wheel spin");
                Step(view,false,false);
                Check(!copy.frontLights[0].enabled,"Light did not switch off.");
                CheckRotation(copy.leftDoor.pivot,rest,"Closed pose");
                CheckRotation(copy.wheels[0].pivot,rolling,"Offline wheel");
                CheckRotation(door,rest,"Source pose");
                Check(body.sharedMaterial==original && original.GetColor("_BaseColor")==originalColor,
                      "A source material was modified.");
            }
            finally
            {
                // OnDestroy isn't guaranteed for an edit-mode object that never ran.
                Method(typeof(VehicleBinding),"ReleaseMaterials").Invoke(copy,null);
            }
            Check(!paint && original,"Only the instance material should be released.");
            Debug.Log("[VehicleBinding] PASS: fallback, validation, isolated clone, local axes, lights, shared materials and release.");
        }
        finally
        {
            EditorSceneManager.ClosePreviewScene(scene);
            if (original) DestroyImmediate(original);
        }
    }

    static GameObject Temporary(string name,Scene scene,Transform parent=null)
    {
        var go=EditorUtility.CreateGameObjectWithHideFlags(name,HideFlags.HideAndDontSave);
        SceneManager.MoveGameObjectToScene(go,scene);
        if (parent) go.transform.SetParent(parent,false);
        return go;
    }

    static MeshRenderer AddMesh(GameObject obj,Mesh mesh,Material material)
    {
        obj.AddComponent<MeshFilter>().sharedMesh=mesh;
        var renderer=obj.AddComponent<MeshRenderer>();
        renderer.sharedMaterial=material;
        return renderer;
    }

    // Exercise the production adapter across the Assembly-CSharp-Editor boundary
    // without exposing internal telemetry and view contracts as public game APIs.
    static object Create(GameObject source,Transform parent,out string reason)
    {
        object[] args={source,parent,null,null};
        bool ok=(bool)Method(typeof(VehicleBinding),"TryInstantiate").Invoke(null,args);
        reason=(string)args[3];
        Check(ok==(args[2]!=null),"Inconsistent adapter result.");
        return args[2];
    }

    static void Reject(GameObject source,Transform parent,string label)
    {
        Check(Create(source,parent,out var reason)==null && !string.IsNullOrEmpty(reason)
              && parent.childCount==0,"Expected a clean fallback for " + label);
    }

    static void Step(object view,bool open,bool online)
    {
        var apply=Method(view.GetType(),"Apply");
        var telemetry=apply.GetParameters()[0].ParameterType;
        string json="{\"vehicleId\":\"CAR_002\",\"speed\":3.6,\"headlight\":" + (open?"true":"false") +
                    ",\"leftDoor\":" + (open?"true":"false") + ",\"online\":" + (online?"true":"false") + "}";
        object state=JsonUtility.FromJson(json,telemetry);
        apply.Invoke(view,new[] { state });
        Method(view.GetType(),"Animate").Invoke(view,new object[] { state,1f });
    }

    static MethodInfo Method(Type owner,string name) =>
        owner.GetMethod(name,BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance)
        ?? throw new MissingMethodException(owner.FullName,name);

    static void CheckRotation(Transform pivot,Quaternion expected,string label) =>
        Check(Quaternion.Angle(pivot.localRotation,expected)<.1f,label+" rotation mismatch.");

    static void Check(bool ok,string reason)
    {
        if (!ok) throw new InvalidOperationException("[VehicleBinding] "+reason);
    }
}
