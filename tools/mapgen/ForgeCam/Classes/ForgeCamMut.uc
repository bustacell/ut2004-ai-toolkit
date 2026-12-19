//=============================================================================
// ForgeCam: automatic camera tour for generated maps (UT2004 AI Toolkit).
// Every Note actor with Tag=ForgeCam in the map is a viewpoint (its Location and Rotation, its Text = label).
// Join as a spectator with this mutator: the tour hides the HUD, moves the view to each viewpoint, takes a
// screenshot ("shot") and quits the game after the last one. No mouse or keyboard input needed.
//   DM-Name?Game=XGame.xDeathMatch?SpectatorOnly=1?Mutator=ForgeCam.ForgeCamMut
// URL options: ?ForgeSettle=<seconds before the first shot> ?ForgeBots=<seconds of bot play, then shots from
// bot views; NumBots=n adds the bots> ?ForgeKeep=1 (do not quit at the end).
// ?ForgeFilm=<seconds>: director mode instead of the tour: follow the bots (behind view), cut to the bot that is
// fighting every few seconds, stay on a bot that dies for a moment, quit after <seconds>. ?ForgeDist=<n> sets the
// chase camera distance (PlayerController.CameraDist). ?ForgePov=<0..1>: share of first-person shots (default 0.6). Every cut is logged ("ForgeFilm cut <time> <bot>"),
// and every kill ("ForgeFilm kill ...", see ForgeKills).
// Note actors with Tag=ForgeFilm are fixed cameras: when there is no room behind a bot for the chase camera (or
// now and then anyway) the director cuts to a fixed camera that sees the bot and pans with it.
// ?ForgeFly=<speed uu/s>: camera flight instead: through the Note actors with Tag=ForgeFly in the order of the number
// in their Text ("fly 3"), on a smooth Catmull-Rom curve, looking along each Note's own rotation (interpolated), FOV
// from the first Note's "fov=". Holds 2 s on the first Note, then flies, quits at the end. Logs "ForgeFly start".
// ?ForgeSpeed=<0.1..1>: the whole game runs slower by this factor, so a live recording misses nothing.

//=============================================================================
class ForgeCamMut extends Mutator;

var array<Note> Cams;
var int Idx, Phase, BotShots;
var PlayerController PC;
var float Settle, BotTime;
var bool bKeep;
var float FilmTime, FilmStart, ShotStart, ShotLen, DeadAt;
var Pawn Cur;
var array<Note> FilmCams;
var bool bTrack;
var rotator TrackRot;
var float LostAt;
var bool bDrone;
var vector CamPos;
var int CamAng, RefYaw;
var vector DroneTarget;
var float SpotAge;
var float PovShare;
var array<Note> Fly;
var array<float> FlyLen;
var float FlySpeed, FlyT, FlyHold, GameRate;

function PostBeginPlay()
{
    local Note N;
    local string URL;

    Super.PostBeginPlay();
    foreach AllActors(class'Note', N)
    {
        if (N.Tag == 'ForgeCam')
            Cams[Cams.Length] = N;
        if (N.Tag == 'ForgeFilm')
            FilmCams[FilmCams.Length] = N;
    }
    URL = Level.GetLocalURL();
    Settle = float(OptionOf(URL, "ForgeSettle", "5"));
    BotTime = float(OptionOf(URL, "ForgeBots", "0"));
    bKeep = OptionOf(URL, "ForgeKeep", "0") == "1";
    FilmTime = float(OptionOf(URL, "ForgeFilm", "0"));
    PovShare = float(OptionOf(URL, "ForgePov", "0.6"));
    FlySpeed = float(OptionOf(URL, "ForgeFly", "0"));
    GameRate = FClamp(float(OptionOf(URL, "ForgeSpeed", "1")), 0.1, 1);
    if (FlySpeed > 0)
        SortFly();
    Log("ForgeCam: " $ Cams.Length $ " viewpoints, " $ FilmCams.Length $ " film cameras, bot time " $ BotTime);
    SetTimer(Settle, false);
}

static function string OptionOf(string URL, string Key, string Def)
{
    local int i;
    local string S;

    i = InStr(Caps(URL), "?" $ Caps(Key) $ "=");
    if (i < 0)
        return Def;
    S = Mid(URL, i + Len(Key) + 2);
    i = InStr(S, "?");
    if (i >= 0)
        S = Left(S, i);
    return S;
}

static function float FOVOf(string Text)
{
    local int i;
    local string S;

    i = InStr(Caps(Text), "FOV=");
    if (i < 0)
        return 90;
    S = Mid(Text, i + 4);
    i = InStr(S, " ");
    if (i >= 0)
        S = Left(S, i);
    return FClamp(float(S), 10, 170);
}

function SetFOV(float F)
{
    PC.DefaultFOV = F;
    PC.DesiredFOV = F;
    PC.FOVAngle = F;
}

function SetPickupsHidden(bool bHide)
{
    local Actor A;

    // pickups, their bases and whatever the bases own (glow emitters); bHidden alone does not stop every one
    // of them from drawing, so the draw type goes too
    foreach AllActors(class'Actor', A)
        if (Pickup(A) != None || xPickupBase(A) != None || xPickupBase(A.Owner) != None)
        {
            A.bHidden = bHide;
            if (bHide)
                A.SetDrawType(DT_None);
        }
}

function FindPC()
{
    local Controller C;

    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (PlayerController(C) != None)
        {
            PC = PlayerController(C);
            return;
        }
}

function Timer()
{
    local Rotator R;
    local Controller C;
    local int n;

    if (PC == None)
        FindPC();
    if (PC == None)
    {
        SetTimer(1.0, false);
        return;
    }
    if (PC.myHUD != None)
        PC.myHUD.bHideHUD = true;
    if (GameRate < 1)
        Level.TimeDilation = 1.1 * GameRate;   // 1.1 is the game's own normal speed
    if (FlySpeed > 0)
    {
        if (FlyHold == 0)
        {
            PC.SetViewTarget(PC);
            PC.bBehindView = false;
            PC.bCollideWorld = false;
            PC.SetCollision(false, false, false);
            SetFOV(FOVOf(Fly[0].Text));
            SetPickupsHidden(InStr(Caps(Fly[0].Text), "CLEAN") >= 0);
            PC.SetLocation(Fly[0].Location);
            PC.SetRotation(Fly[0].Rotation);
            PC.ClientSetRotation(Fly[0].Rotation);
            FlyHold = Level.TimeSeconds;
            Log("ForgeFly start, " $ Fly.Length $ " points");
            SetTimer(3.0, false);
            return;
        }
        FlyT = 0.0001;   // Tick moves the camera from now on
        return;
    }
    if (FilmTime > 0)
    {
        Film();
        return;
    }
    PC.bBehindView = false;
    if (Idx < Cams.Length)
    {
        if (Phase == 0)
        {
            // move the spectator to the viewpoint and wait a moment for streaming and the view to settle
            PC.SetViewTarget(PC);
            // a spectator still collides with the world: switch that off, or SetLocation fails near geometry
            PC.bCollideWorld = false;
            PC.SetCollision(false, false, false);
            if (!PC.SetLocation(Cams[Idx].Location))
                Log("ForgeCam: could not move to viewpoint " $ Idx);
            R = Cams[Idx].Rotation;
            PC.SetRotation(R);
            PC.ClientSetRotation(R);
            // a viewpoint can carry its lens: Text "label fov=92" (horizontal degrees), default 90
            SetFOV(FOVOf(Cams[Idx].Text));
            // "clean" in the Text: hide pickups and their bases for this shot (photo comparison views)
            SetPickupsHidden(InStr(Caps(Cams[Idx].Text), "CLEAN") >= 0);
            Phase = 1;
            SetTimer(0.6, false);
            return;
        }
        Log("ForgeCam shot " $ Idx $ " " $ Cams[Idx].Text);
        PC.ConsoleCommand("shot");
        Idx++;
        Phase = 0;
        SetTimer(0.4, false);
        return;
    }
    if (BotTime > 0)
    {
        // bot play: wait once, then follow bots (behind view) and take a few shots
        if (BotShots == 0)
        {
            Log("ForgeCam bots: waiting " $ BotTime $ " s");
            BotShots = 1;
            SetTimer(BotTime, false);
            return;
        }
        if (BotShots <= 6)
        {
            n = 0;
            for (C = Level.ControllerList; C != None; C = C.NextController)
                if (AIController(C) != None && C.Pawn != None)
                {
                    if (n == BotShots - 1)
                    {
                        PC.SetViewTarget(C.Pawn);
                        PC.bBehindView = true;
                        break;
                    }
                    n++;
                }
            if (Phase == 0)
            {
                Phase = 1;
                SetTimer(1.5, false);
                return;
            }
            Log("ForgeCam bot shot " $ BotShots);
            PC.ConsoleCommand("shot");
            Phase = 0;
            BotShots++;
            SetTimer(2.0, false);
            return;
        }
    }
    if (Phase != 9)
    {
        // give the last screenshot time to be written before quitting
        Log("ForgeCam: tour done");
        Phase = 9;
        SetTimer(2.0, false);
        return;
    }
    if (!bKeep)
        PC.ConsoleCommand("exit");
}

// the fixed camera that sees P best: clear line, not too near, not too far (about 6 m is ideal)
function Note FilmCamFor(Pawn P)
{
    local int i;
    local float D, S, BestS;
    local Note Best;

    BestS = 1000000;   // no exponent literals in UnrealScript (1e9 reads as 1)
    for (i = 0; i < FilmCams.Length; i++)
    {
        D = VSize(FilmCams[i].Location - P.Location);
        if (D < 250 || D > 1600 || !FastTrace(P.Location, FilmCams[i].Location))
            continue;
        S = Abs(D - 600) + 200 * FRand();
        if (S < BestS)
        {
            BestS = S;
            Best = FilmCams[i];
        }
    }
    return Best;
}

// cut to bot C: chase camera when there is room behind it, else (or now and then) a fixed camera panning with it
function Shoot(Controller C, float T)
{
    local Note Cam;
    local bool bRoom;
    local vector Back;
    local string Kind;

    Cam = FilmCamFor(C.Pawn);
    // room behind the bot for the stock chase camera?
    Back = vector(C.Pawn.Rotation);
    Back.Z = 0;
    bRoom = FastTrace(C.Pawn.Location - Normal(Back) * 200 + vect(0, 0, 40), C.Pawn.Location + vect(0, 0, 40));
    if (Cam != None && FRand() < 0.2)
    {
        bTrack = true;
        bDrone = false;
        PC.SetViewTarget(PC);
        PC.ClientSetViewTarget(PC);
        PC.bBehindView = false;
        PC.ClientSetBehindView(false);
        PC.bCollideWorld = false;
        PC.SetCollision(false, false, false);
        PC.SetLocation(Cam.Location);
        TrackRot = rotator(C.Pawn.Location - Cam.Location);
        TrackRot.Pitch = ClampPitch(TrackRot.Pitch);
        PC.SetRotation(TrackRot);
        PC.ClientSetRotation(TrackRot);
        SetFOV(68);
        LostAt = 0;
        Kind = "fixed " $ Cam.Name;
    }
    else
    {
        if (FRand() < PovShare)
        {
            // first person through the bot's eyes, like a player's own demo
            bTrack = false;
            bDrone = false;
            PC.SetViewTarget(C.Pawn);
            PC.ClientSetViewTarget(C.Pawn);
            PC.bBehindView = false;
            PC.ClientSetBehindView(false);
            SetFOV(90);
            Log("ForgeFilm cut " $ (T - FilmStart) $ " " $ C.PlayerReplicationInfo.PlayerName $ " pov");
            return;
        }
        if (bRoom)
        {
            // stock chase camera
            bTrack = false;
            bDrone = false;
            PC.SetViewTarget(C.Pawn);
            PC.ClientSetViewTarget(C.Pawn);
            PC.bBehindView = true;
            PC.ClientSetBehindView(true);
            SetFOV(90);
            Log("ForgeFilm cut " $ (T - FilmStart) $ " " $ C.PlayerReplicationInfo.PlayerName $ " chase");
            return;
        }
        // no room: drone, a free spot around the bot, gliding after it (see Tick)
        bTrack = false;
        bDrone = true;
        RefYaw = C.Pawn.Rotation.Yaw;
        CamAng = 32768;
        CamPos = DroneSpot(C.Pawn);
        DroneTarget = CamPos;
        PC.SetViewTarget(PC);
        PC.ClientSetViewTarget(PC);
        PC.bBehindView = false;
        PC.ClientSetBehindView(false);
        PC.bCollideWorld = false;
        PC.SetCollision(false, false, false);
        PC.SetLocation(CamPos);
        TrackRot = rotator(C.Pawn.Location - CamPos);
        TrackRot.Roll = 0;
        PC.SetRotation(TrackRot);
        PC.ClientSetRotation(TrackRot);
        SetFOV(78);
        Kind = "drone";
    }
    Log("ForgeFilm cut " $ (T - FilmStart) $ " " $ C.PlayerReplicationInfo.PlayerName $ " " $ Kind);
}

// fixed cameras look down at most 18 degrees (steeper makes the walls lean), up at most 8
static function int ClampPitch(int P)
{
    P = P & 65535;
    if (P > 32767)
        P -= 65536;
    return Clamp(P, -3277, 1456);
}

// the best camera spot near P: 12 directions x 3 distances around the bot. A spot counts only if the whole view
// cone to the bot is clear (centre, both sides, above), with room behind the camera. Score: far, behind the bot's
// (smoothed) heading, and the last spot's direction (no flipping sides).
function vector DroneSpot(Pawn P)
{
    local int i, j, A, BestA;
    local float Dist, S, BestS;
    local vector Dir, Side, Cand, Eye, Best;
    local rotator R;

    Eye = P.Location + vect(0, 0, 30);
    BestS = -1;
    for (j = 0; j < 3; j++)
    {
        Dist = 320 - 75 * j;
        for (i = 0; i < 12; i++)
        {
            A = i * 5461;
            R.Yaw = RefYaw + A;
            Dir = vector(R);
            Side = Dir cross vect(0, 0, 1);
            Cand = Eye + Dir * Dist + vect(0, 0, 60);
            if (!FastTrace(Cand, Eye) || !FastTrace(Cand, Eye + Side * 70) || !FastTrace(Cand, Eye - Side * 70)
                || !FastTrace(Cand, Eye + vect(0, 0, 70)) || !FastTrace(Cand + Dir * 45, Cand))
                continue;
            // behind the bot = A near 32768
            S = Dist / 100 - 1.5 * Cos(A * 3.14159 / 32768);
            if (Abs(((A - CamAng) & 65535) - 32768) > 30000)
                S += 1.5;
            if (S > BestS)
            {
                BestS = S;
                Best = Cand;
                BestA = A;
            }
        }
    }
    if (BestS < 0)
        return Eye + vect(0, 0, 60);
    CamAng = BestA;
    return Best;
}

static function int FlyNum(string Text)
{
    local int i;

    i = InStr(Caps(Text), "FLY ");
    if (i < 0)
        return 999;
    return int(Mid(Text, i + 4));
}

function SortFly()
{
    local Note N, T;
    local int i, j;

    foreach AllActors(class'Note', N)
        if (N.Tag == 'ForgeFly')
            Fly[Fly.Length] = N;
    for (i = 1; i < Fly.Length; i++)
        for (j = i; j > 0 && FlyNum(Fly[j - 1].Text) > FlyNum(Fly[j].Text); j--)
        {
            T = Fly[j];
            Fly[j] = Fly[j - 1];
            Fly[j - 1] = T;
        }
    FlyLen.Length = Fly.Length;
    for (i = 1; i < Fly.Length; i++)
        FlyLen[i] = VSize(Fly[i].Location - Fly[i - 1].Location);
}

static function vector CR(vector P0, vector P1, vector P2, vector P3, float T)
{
    return 0.5 * ((2 * P1) + (P2 - P0) * T + (2 * P0 - 5 * P1 + 4 * P2 - P3) * T * T + (3 * P1 - P0 - 3 * P2 + P3) * T * T * T);
}

// flight: FlyT = distance flown; find the segment, ease in at the start and out at the end
function FlyStep(float DT)
{
    local int i, n;
    local float D, Total, U, Ease;
    local vector X0, X1, X2, X3;
    local rotator R0, R1, R;

    n = Fly.Length;
    for (i = 1; i < n; i++)
        Total += FlyLen[i];
    Ease = FMin(1.0, FMin(FlyT / 250 + 0.15, (Total - FlyT) / 250 + 0.15));
    FlyT += FlySpeed * Ease * DT;
    if (FlyT >= Total)
    {
        Log("ForgeFly end");
        FlySpeed = 0;
        if (!bKeep)
            PC.ConsoleCommand("exit");
        return;
    }
    D = FlyT;
    for (i = 1; i < n && D > FlyLen[i]; i++)
        D -= FlyLen[i];
    U = D / FMax(1, FlyLen[i]);
    X1 = Fly[i - 1].Location;
    X2 = Fly[i].Location;
    if (i >= 2) X0 = Fly[i - 2].Location; else X0 = X1 - (X2 - X1);
    if (i + 1 < n) X3 = Fly[i + 1].Location; else X3 = X2 + (X2 - X1);
    PC.SetLocation(CR(X0, X1, X2, X3, U));
    // rotation: blend the two Notes' rotations along the shortest way (smoothstep)
    R0 = Fly[i - 1].Rotation;
    R1 = Fly[i].Rotation;
    U = U * U * (3 - 2 * U);
    R = R0 + Normalize(R1 - R0) * U;
    R.Roll = 0;
    PC.SetRotation(R);
    PC.ClientSetRotation(R);
}

function Tick(float DT)
{
    if (PC != None && PC.myHUD != None && (FlySpeed > 0 || FilmTime > 0))
        PC.myHUD.bHideHUD = true;   // the HUD comes back when the view target changes
    if (FlyT > 0 && FlySpeed > 0 && PC != None)
    {
        FlyStep(DT);
        return;
    }
    TrackTick(DT);
}

function TrackTick(float DT)
{
    local rotator D;
    local vector Look, Spot;
    local int DY;

    if (PC == None || Cur == None || (!bTrack && !bDrone))
        return;
    Look = Cur.Location + vect(0, 0, 25);
    if (bDrone)
    {
        // follow the bot's heading slowly, glide to the spot, keep the line of sight
        DY = (Cur.Rotation.Yaw - RefYaw) & 65535;
        if (DY > 32767)
            DY -= 65536;
        RefYaw += int(DY * FMin(1.0, DT * 1.5));
        // a new spot ten times a second; glide there
        SpotAge += DT;
        if (SpotAge > 0.1 || VSize(DroneTarget) == 0)
        {
            DroneTarget = DroneSpot(Cur);
            SpotAge = 0;
        }
        Spot = DroneTarget;
        CamPos += (Spot - CamPos) * FMin(1.0, DT * 3.0);
        if (!FastTrace(CamPos, Look))
            CamPos = Spot;
        PC.SetLocation(CamPos);
        // frame the bot together with the enemy it is fighting
        if (Cur.Controller != None && Cur.Controller.Enemy != None && VSize(Cur.Controller.Enemy.Location - Look) < 1500
            && FastTrace(Cur.Controller.Enemy.Location, CamPos))
            Look = Look * 0.7 + Cur.Controller.Enemy.Location * 0.3;
    }
    D = Normalize(rotator(Look - PC.Location) - TrackRot);
    TrackRot = Normalize(TrackRot + D * FMin(1.0, DT * 5.0));
    TrackRot.Roll = 0;
    TrackRot.Pitch = ClampPitch(TrackRot.Pitch);
    PC.SetRotation(TrackRot);
    PC.ClientSetRotation(TrackRot);
}

// how worth watching a bot is right now: sees its enemy, is firing; a little chance, less for the current one
function float Score(Controller C)
{
    local float S;

    if (C.Pawn == None || C.Pawn.Health <= 0)
        return -1;
    S = FRand();
    if (C.Enemy != None && C.LineOfSightTo(C.Enemy))
        S += 5;
    if (C.bFire != 0 || C.bAltFire != 0)
        S += 3;
    if (C.Pawn == Cur)
        S -= 2.5;
    return S;
}

function Film()
{
    local Controller C, Best;
    local float S, BestS, T;
    local ForgeKills Kills;

    T = Level.TimeSeconds;
    if (FilmStart == 0)
    {
        FilmStart = T;
        if (OptionOf(Level.GetLocalURL(), "ForgeDist", "") != "")
            PC.CameraDist = float(OptionOf(Level.GetLocalURL(), "ForgeDist", "9"));
        Kills = Spawn(class'ForgeKills');
        if (Kills != None)
        {
            Kills.Cam = self;
            if (Level.Game.GameRulesModifiers == None)
                Level.Game.GameRulesModifiers = Kills;
            else
                Level.Game.GameRulesModifiers.AddGameRules(Kills);
        }
        Log("ForgeFilm: rolling for " $ FilmTime $ " s");
    }
    if (T - FilmStart > FilmTime)
    {
        Log("ForgeFilm: cut at end");
        if (!bKeep)
            PC.ConsoleCommand("exit");
        return;
    }
    if (Cur != None && Cur.Health <= 0 && DeadAt == 0)
        DeadAt = T;
    // a fixed camera that lost sight of its bot for 0.8 s cuts away
    if (bTrack && Cur != None && Cur.Health > 0)
    {
        if (FastTrace(Cur.Location, PC.Location))
            LostAt = 0;
        else if (LostAt == 0)
            LostAt = T;
        else if (T - LostAt > 0.8)
            ShotStart = -100;
    }
    // keep the shot while it is young, unless the bot died more than 1.2 s ago or is gone
    if (Cur != None && Cur.Health > 0 && T - ShotStart < ShotLen)
    {
        SetTimer(0.25, false);
        return;
    }
    if (Cur != None && DeadAt > 0 && T - DeadAt < 1.2)
    {
        SetTimer(0.25, false);
        return;
    }
    BestS = -1;
    for (C = Level.ControllerList; C != None; C = C.NextController)
        if (AIController(C) != None)
        {
            S = Score(C);
            if (S > BestS)
            {
                BestS = S;
                Best = C;
            }
        }
    if (Best != None && (Best.Pawn != Cur || Cur == None || bTrack))
    {
        Cur = Best.Pawn;
        Shoot(Best, T);
    }
    ShotStart = T;
    ShotLen = 3.5 + 3.5 * FRand();
    DeadAt = 0;
    SetTimer(0.25, false);
}

defaultproperties
{
    FriendlyName="ForgeCam"
    Description="Camera tour over the ForgeCam viewpoints of a generated map, then quit."
}
