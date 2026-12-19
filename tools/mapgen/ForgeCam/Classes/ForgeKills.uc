//=============================================================================
// ForgeKills: writes every kill of a filmed match into the log, on the same clock as the director's cuts:
//   ForgeFilm kill <seconds since rolling> <killer|victim|off> <killer name> > <victim name>
// killer / victim: the bot on camera made the kill / died; off: it happened away from the camera. film_pick.py
// prefers clips with kills on camera. Only listens: scores and rules stay as they are. Suicides, falls and team
// kills are left out. Spawned by ForgeCamMut when a film starts rolling.
//=============================================================================
class ForgeKills extends GameRules;

var ForgeCamMut Cam;

function ScoreKill(Controller Killer, Controller Killed)
{
    local string Who;

    if (Cam != None && Killer != None && Killed != None && Killer != Killed
        && Killer.PlayerReplicationInfo != None && Killed.PlayerReplicationInfo != None
        && (Killer.PlayerReplicationInfo.Team == None
            || Killer.PlayerReplicationInfo.Team != Killed.PlayerReplicationInfo.Team))
    {
        Who = "off";
        if (Cam.Cur != None && Killer.Pawn == Cam.Cur)
            Who = "killer";
        else if (Cam.Cur != None && Killed.Pawn == Cam.Cur)
            Who = "victim";
        Log("ForgeFilm kill " $ (Level.TimeSeconds - Cam.FilmStart) $ " " $ Who $ " "
            $ Killer.PlayerReplicationInfo.PlayerName $ " > " $ Killed.PlayerReplicationInfo.PlayerName);
    }
    Super.ScoreKill(Killer, Killed);
}

defaultproperties
{
}
