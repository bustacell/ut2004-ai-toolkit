//=============================================================================
// ForgeTiles: films a camera move in more detail than the game window has (UT2004 AI Toolkit, Film-4K.ps1).
// For every picture of the film the world moves one step and then stands still, while the view turns to each piece
// of the picture and a screenshot of it is saved. tile_shot.py joins the pieces.
// The pieces come from the .ini the game was started with, one line per picture of the film:
//   [ForgeCam.ForgeTiles]
//   Shot=number,x,y,z,halfwidth,halfheight,pitch,yaw,roll[,pitch,yaw,roll ...]
// halfwidth/halfheight: the smallest view that covers every piece, as tangents of half the angle.
// How far the world moves per picture is set by FIXEDFPS on the command line of the game, not by the game speed.
// URL options: ?ForgeSettle=<seconds before the film starts>
// ?ForgeWiden=0: this build of the game does not widen the view on wide screens (older patches).
// Logs "ForgeTiles <number> <level time in 1/10000 s>" for every picture and "ForgeTiles DONE" at the end. Does not quit the game:
// screenshots are still being written then.
//=============================================================================
class ForgeTiles extends Mutator
    config(System);

var config array<string> Shot;

var PlayerController PC;
var ForgeTick Ticker;
var array<int> Order;
var array<string> V;
var int Now, Piece, Pieces;
var float Aspect;
var bool bRoll, bWiden;

function PostBeginPlay()
{
    local int i, n;

    Super.PostBeginPlay();
    for (i = 0; i < Shot.Length; i++)       // by number: the order of the lines is not guaranteed
    {
        n = int(Left(Shot[i], InStr(Shot[i], ",")));
        Order[n] = i;
    }
    bWiden = class'ForgeCamMut'.static.OptionOf(Level.GetLocalURL(), "ForgeWiden", "1") != "0";
    Log("ForgeTiles: " $ Shot.Length $ " pictures");
    SetTimer(FMax(1, float(class'ForgeCamMut'.static.OptionOf(Level.GetLocalURL(), "ForgeSettle", "8"))), false);
}

function Timer()
{
    local Controller C;
    local Pawn P;
    local int n;

    for (C = Level.ControllerList; C != None && PC == None; C = C.NextController)
        PC = PlayerController(C);
    if (PC == None || PC.Player == None)
    {
        PC = None;
        SetTimer(1, false);
        return;
    }
    PC.SetViewTarget(PC);
    PC.bBehindView = false;
    PC.bCollideWorld = false;
    PC.SetCollision(false, false, false);
    Ticker = ForgeTick(PC.Player.InteractionMaster.AddInteraction("ForgeCam.ForgeTick", PC.Player));
    Ticker.Film = self;
    bRoll = Shot.Length > 0;
    foreach DynamicActors(class'Pawn', P)
    {
        n++;
        Log("ForgeTiles player at " $ P.Location);
    }
    Log("ForgeTiles ROLL " $ Level.TimeSeconds $ ", players: " $ n);
}

// once per drawn picture: save the piece that was drawn last, then look at the next one
function Step()
{
    if (!bRoll || Aspect == 0)
        return;
    if (Piece > 0)
        PC.ConsoleCommand("shot");
    if (Piece == Pieces && Pieces > 0)      // all pieces saved: let the world move one step
    {
        Level.Pauser = None;
        Piece = 0;
        Pieces = 0;
        Now++;
        return;
    }
    if (Piece == 0)
    {
        Level.Pauser = PC.PlayerReplicationInfo;
        if (Now >= Shot.Length)
        {
            bRoll = false;
            Log("ForgeTiles DONE");
            return;
        }
        V.Length = 0;
        Split(Shot[Order[Now]], ",", V);
        Pieces = (V.Length - 6) / 3;
        Log("ForgeTiles " $ Now $ " " $ int(Level.TimeSeconds * 10000));
    }
    Look();
    Piece++;
}

function Look()
{
    local vector P;
    local rotator R;
    local float F;

    P.X = float(V[1]);
    P.Y = float(V[2]);
    P.Z = float(V[3]);
    R.Pitch = int(V[6 + Piece * 3]);
    R.Yaw = int(V[7 + Piece * 3]);
    R.Roll = int(V[8 + Piece * 3]);
    F = FMax(float(V[4]), float(V[5]) * Aspect);
    if (bWiden)
        F /= Aspect * 0.75;                 // the FOV of the game is the one of a 4:3 screen
    F = 2 * Atan(F, 1) * 180 / Pi;
    if (PC.myHUD != None)
        PC.myHUD.bHideHUD = true;
    PC.SetLocation(P);
    PC.SetRotation(R);
    PC.ClientSetRotation(R);
    PC.DefaultFOV = F;
    PC.DesiredFOV = F;
    PC.FOVAngle = F;
}

defaultproperties
{
    FriendlyName="ForgeTiles"
}
