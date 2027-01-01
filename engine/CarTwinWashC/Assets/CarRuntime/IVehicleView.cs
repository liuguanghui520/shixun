namespace CarTwin.Runtime
{
    internal interface IVehicleView
    {
        void Apply(Telemetry state);
        void Animate(Telemetry state, float delta);
    }
}
