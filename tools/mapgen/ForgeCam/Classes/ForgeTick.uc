//=============================================================================
// ForgeTick: calls ForgeTiles on every picture, also while the world stands still (actors get no Tick in a pause,
// interactions do), and tells it how large the picture is.
//=============================================================================
class ForgeTick extends Interaction;

var ForgeTiles Film;

function Tick(float DeltaTime)
{
    if (Film != None)
        Film.Step();
}

function PostRender(Canvas C)
{
    if (Film != None)
        Film.Aspect = C.SizeX / float(C.SizeY);
}

// the level goes away: let go of it
event NotifyLevelChange()
{
    Film = None;
    Master.RemoveInteraction(self);
}

defaultproperties
{
    bActive=True
    bVisible=True
    bRequiresTick=True
}
