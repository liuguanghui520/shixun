#ifndef CAR_DRIVE_E_REAR
#define CAR_DRIVE_E_REAR
// Original opaque batches, unarticulated vehicle coordinates in metres.
// Rear is -Z. A shared amber or chrome material may include unrelated parts.
// Select the cell body *and* the lens cross-section, never the entire batch.
half3 DERearRadiance(float3 p, float facing, float4 state)
{
    float x=abs(p.x);
    float stopWhite=0.,turnAmber=0.;
    UNITY_BRANCH if(state.x<1.5)
    {
        // PV10 tail cluster: 836-174 and 836+168 mm. Leave the two red
        // cell ranges, frame rails, side marker and plate lamps untouched.
        float face=smoothstep(3.034,3.045,-p.z)*(1.-smoothstep(3.048,3.052,-p.z));
        float h=face*(1.-smoothstep(.051,.064,abs(p.y-.980)));
        stopWhite=h*(1.-smoothstep(.036,.0445,abs(x-.662)));
        turnAmber=h*(1.-smoothstep(.038,.0475,abs(x-1.004)));
    }
    else
    {
        // pv_rig._lights wraps each strip around the rear shoulder.
        float q=x-.728;
        float depth=-p.z+1.7*q*q;
        float h=smoothstep(2.546,2.553,depth)*(1.-smoothstep(2.556,2.560,depth))
               *(1.-smoothstep(.046,.056,abs(x-.790)));
        stopWhite=h*(1.-smoothstep(.019,.026,abs(p.y-.906)));
        turnAmber=h*(1.-smoothstep(.019,.0265,abs(p.y-.967)));
    }
    float lobe=.38+.62*facing*facing;
    float side=p.x*state.z>0.?1.:0.;
    return (half3)(lobe*(float3(2.20,2.41,2.52)*stopWhite*state.y+
                           float3(3.02,.73,.034)*turnAmber*side));
}
#endif
