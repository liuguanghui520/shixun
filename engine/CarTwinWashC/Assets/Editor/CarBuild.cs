using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

// A single empty scene hosts the runtime bootstrap in Assets/CarRuntime.
public static class CarBuild
{
    const string ScenePath = "Assets/Start.unity";
    const string PipelinePath = "Assets/CarURP.asset";
    const string RendererPath = "Assets/CarRenderer.asset";

    [MenuItem("Car/Configure WebGPU")]
    public static void Configure()
    {
        if(Directory.GetParent(Application.dataPath).Name!="CarTwinWashC")
            throw new InvalidOperationException("Expected isolated CarTwinWashC project");
        var pipeline = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(PipelinePath);
        if (pipeline == null)
        {
            var src = AssetDatabase.LoadAssetAtPath<UniversalRendererData>(
                "Packages/com.unity.render-pipelines.universal/Runtime/Data/UniversalRendererData.asset");
            if (!src) throw new InvalidOperationException("Missing URP renderer data");
            var renderer = AssetDatabase.LoadAssetAtPath<UniversalRendererData>(RendererPath);
            if (!renderer)
            {
                renderer = UnityEngine.Object.Instantiate(src);
                AssetDatabase.CreateAsset(renderer, RendererPath);
            }
            pipeline = UniversalRenderPipelineAsset.Create(renderer);
            AssetDatabase.CreateAsset(pipeline, PipelinePath);
        }
        // The renderer shipped in this editor's package defaults to Deferred.
        // Keep the same Forward path as the WebGL reference for a controlled comparison.
        var forward = AssetDatabase.LoadAssetAtPath<UniversalRendererData>(RendererPath);
        if (!forward) throw new InvalidOperationException("Missing CarRenderer");
        forward.renderingMode = RenderingMode.Forward;
        EditorUtility.SetDirty(forward);
        pipeline.msaaSampleCount = 1;
        pipeline.renderScale = 1;
        pipeline.supportsHDR = true;
        pipeline.shadowDistance = 22;
        pipeline.shadowCascadeCount = 2; // retain the cascaded variant in the player
        pipeline.shadowDepthBias = .68f;
        pipeline.shadowNormalBias = .58f;
        var serialized = new SerializedObject(pipeline);
        serialized.FindProperty("m_SoftShadowsSupported").boolValue = true;
        serialized.FindProperty("m_MainLightShadowsSupported").boolValue = true;
        serialized.FindProperty("m_MainLightShadowmapResolution").intValue = 2048;
        serialized.FindProperty("m_AdditionalLightsRenderingMode").intValue = (int)LightRenderingMode.PerPixel;
        serialized.FindProperty("m_AdditionalLightsPerObjectLimit").intValue = 6;
        serialized.ApplyModifiedPropertiesWithoutUndo();
        EditorUtility.SetDirty(pipeline);
        GraphicsSettings.defaultRenderPipeline = pipeline;
        QualitySettings.renderPipeline = pipeline;
        PlayerSettings.productName = "WashC | Solar tower";
        PlayerSettings.companyName = "CarTwin";
        PlayerSettings.colorSpace = ColorSpace.Linear;
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.WebGL, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.WebGL, new []{ GraphicsDeviceType.WebGPU });
        var apis = PlayerSettings.GetGraphicsAPIs(BuildTarget.WebGL);
        if (apis.Length != 1 || apis[0] != GraphicsDeviceType.WebGPU)
            throw new InvalidOperationException("Expected WebGPU as the only graphics API");
        Debug.Log("[Car] Graphics API: " + apis[0]);
        PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Disabled;
        PlayerSettings.WebGL.nameFilesAsHashes = false;
        PlayerSettings.WebGL.dataCaching = false;
        PlayerSettings.WebGL.decompressionFallback = false;
        PlayerSettings.WebGL.exceptionSupport = WebGLExceptionSupport.ExplicitlyThrownExceptionsOnly;

        // Reference material variants in Resources. The runtime creates these materials by shader name.
        Directory.CreateDirectory("Assets/Resources");
        AssetDatabase.Refresh();
        KeepMaterial("Universal Render Pipeline/Lit", "CarLit");
        KeepMaterial("Universal Render Pipeline/Lit", "CarLitEmissive", "_EMISSION");
        KeepMaterial("Universal Render Pipeline/Unlit", "CarLED");
        KeepMaterial("CarTwin/PolishedDeck", "CarDeckMirror");
        KeepMaterial("CarTwin/AwakePlate","AwakePlate");
        KeepMaterial("CarTwin/CinemaFilmResolve","CinemaFilmResolve");
        VehicleMaterialLibrary.Ensure();
        KeepMaterial("CarTwin/FieldSky", "FieldSky");
        KeepMaterial("CarTwin/FieldRoad", "FieldRoad");
        foreach(var name in new []{"AutumnRoad","AutumnSky","AutumnMountain","AutumnFlora"})
            KeepMaterial("CarTwin/"+name,name);
        foreach(string slot in new[]{"StationGround","StationSky","StationGuide","WorksPBR","SaltHalo","SolsticeBeam","SolsticeFixture","SolsticeDust","SolsticeScatter"})
            KeepMaterial("CarTwin/"+slot,slot);
        FieldSkyBaker.Bake();
        if (!File.Exists(ScenePath))
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            if (!EditorSceneManager.SaveScene(scene, ScenePath)) throw new InvalidOperationException(ScenePath);
        }
        EditorBuildSettings.scenes = new []{ new EditorBuildSettingsScene(ScenePath, true) };
        AssetDatabase.SaveAssets();
    }

    static void KeepMaterial(string shaderName, string name, params string[] keywords)
    {
        var path = "Assets/Resources/" + name + ".mat";
        var shader = Shader.Find(shaderName);
        if (shader == null) throw new InvalidOperationException("Missing shader " + shaderName);
        var mat = AssetDatabase.LoadAssetAtPath<Material>(path);
        bool fresh = !mat;
        if (fresh) mat = new Material(shader);
        if (mat.shader != shader) mat.shader = shader;
        if (name=="AutumnFlora" || name=="Panel12" || name=="StationMetal" || name=="WorksPBR" || name=="SolsticeFixture" || name=="SolsticeScatter") mat.enableInstancing=true;
        if (keywords.Length > 0) {
            mat.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
            mat.SetColor("_EmissionColor", Color.white);
        }
        mat.shaderKeywords = keywords;
        if (fresh) AssetDatabase.CreateAsset(mat, path);
        else EditorUtility.SetDirty(mat);
    }

    [MenuItem("Car/Build WashC WebGPU")]
    public static void BuildPV()
    {
        if(Directory.GetParent(Application.dataPath).Name!="CarTwinWashC")
            throw new InvalidOperationException("Expected isolated CarTwinWashC project");
        var target=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../build/staging/wash-c/webgpu"));
        var marker=Path.Combine(target,"wash-c.id");
        if(File.Exists(marker))File.Delete(marker);
        foreach(var name in new[]{"CinemaDirector","WashC"})
        {
            var plugin=AssetImporter.GetAtPath("Assets/Plugins/WebGL/"+name+".jslib") as PluginImporter;
            if(!plugin || !plugin.GetCompatibleWithPlatform(BuildTarget.WebGL))
                throw new InvalidOperationException("Missing WebGL event plugin: "+name);
        }
        Configure();
        foreach(var key in new[]{"Pickup02","Cleaner10","Observer07"})
            if(!File.Exists("Assets/Resources/PV/"+key+".prefab"))
                throw new InvalidOperationException("Missing Cinema vehicle prefab: "+key);
        if(!File.Exists("Assets/Resources/PV/WashMotion.bytes"))
            throw new InvalidOperationException("Missing washer motion");
        foreach(string key in new[]{"WashCPile","WashCSpray","WashC/Mechanism/GuideCoat"})
        {
            var material=AssetDatabase.LoadAssetAtPath<Material>("Assets/Resources/"+key+".mat");
            if(!material || !material.shader || material.shader.name=="Hidden/InternalErrorShader")
                throw new InvalidOperationException("Missing WashC material: "+key);
        }
        foreach(var key in new[]{"Mesh","Normal","Surface","Color"})
            if(!File.Exists("Assets/Resources/WashC/Mechanism/Guide"+key+".bytes"))
                throw new InvalidOperationException("Missing WashC guide: "+key);
        ExportWashC(target);
    }

    static void ExportWashC(string target)
    {
        Directory.CreateDirectory(target);
        var build = BuildPipeline.BuildPlayer(new BuildPlayerOptions {
            scenes = new [] { ScenePath }, locationPathName = target, target = BuildTarget.WebGL,
            options = BuildOptions.None
        });
        Debug.Log($"Car build {build.summary.result}: {build.summary.totalSize} bytes in {build.summary.totalTime}");
        if (build.summary.result != BuildResult.Succeeded)
            throw new InvalidOperationException("WebGPU build failed: " + build.summary.totalErrors);
        foreach(string ext in new[]{"loader.js","framework.js","data","wasm"})
        {
            var output=new FileInfo(Path.Combine(target,"Build","webgpu."+ext));
            if(!output.Exists || output.Length==0)throw new InvalidOperationException("Missing "+output.FullName);
        }
        File.WriteAllText(Path.Combine(target,"wash-c.id"),"CarTwinWashC");
    }
}

