#ifndef CAR_DRIVE_D_BAY
#define CAR_DRIVE_D_BAY
// Unity X east, Z north. Coordinates paired with DriveDSite.cs. Keep the
// hardware and projected light in the same local space as the actual rigs.
static const float3 DDWash = float3(16.,0.,-340.65);
static const float3 DDRepair = float3(28.,0.,-340.65);
static const float3 DDSpare = float3(61.,0.,-155.6);
static const float3 DDSocket = DDRepair+float3(.139,1.646,-.342);
static const float3 DDWashFace = DDWash+float3(0.,3.738,-.25661812);
static const float2 DDOldWest = float2(16.93504,-337.57547);
static const float2 DDOldEast = float2(27.622684,-336.86938);
static const float2 DDOldFirst = float2(9.6,-166.65);
#endif
