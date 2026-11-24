// tracker_export.h
//
// Writes the player's position to a small JSON file about ten times a second, so
// another program (ecwolf_tracker.py) can pass it on to a web page.
//
// This header uses only the C++ standard library (and nothing newer than C++98),
// and it knows nothing about ECWolf's own code, so it never has to change when
// ECWolf is updated. The only thing that touches ECWolf is the one call to
// TrackerExport::Write, in APlayerPawn::Tick().
//
// The file looks like this:
//   {"map":"MAP15","x":12.500,"y":45.250,"angle":90.0,"tics":4210,"kills":12,"killTotal":51,
//    "secrets":0,"secretTotal":4,"treasure":7,"treasureTotal":60}
// x and y are in tiles (0 to 64, where 12.5 is the middle of tile 12).
// angle is in degrees: 0 = facing east, 90 = north (up on the map), counter-clockwise.
// tics is the level time in game tics (70 a second). The kill, secret and treasure counts
// are only there when the longer form of Write (the one with the counts) is used.
// "pushed" lists the tiles (x, y from 0 to 63) of the secret walls that have been pushed on
// this level so far: [[12,40],[13,7]]. Two things fill it: PushwallStarted(), which is called from
// the place where ECWolf sets a secret wall moving, and a scanner function that ECWolf's code
// registers with SetScanner(). The scanner looks through the level's secret wall triggers for
// the ones already used, so walls pushed before a saved game was loaded are listed too
// (see apply_tracker_patch.py).
//
// Where the file goes: the environment variable ECWOLF_TRACKER_FILE if it is set, otherwise a
// fixed place in the user's own folder, so it doesn't matter where the game is installed:
//   Windows:     %LOCALAPPDATA%\ECWolfTracker\position.json
//   Linux/Mac:   ~/.cache/ecwolf-tracker/position.json
// ecwolf_tracker.py looks in the same place. (If the folder can't be made, the file is
// "ecwolf_position.json" in the folder ECWolf was started from.)

#ifndef TRACKER_EXPORT_H
#define TRACKER_EXPORT_H

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <utility>
#include <vector>

#if defined(_WIN32)
#include <direct.h>
#else
#include <sys/stat.h>
#include <sys/types.h>
#endif

namespace TrackerExport
{
    // The usual place for the file, in the user's own folder (made if it isn't there yet)
    inline std::string UserFolderPath()
    {
#if defined(_WIN32)
        const char *base = std::getenv("LOCALAPPDATA");
        if(base && *base)
        {
            std::string folder = std::string(base) + "\\ECWolfTracker";
            _mkdir(folder.c_str());
            return folder + "\\position.json";
        }
#else
        const char *home = std::getenv("HOME");
        if(home && *home)
        {
            std::string folder = std::string(home) + "/.cache";
            mkdir(folder.c_str(), 0755);
            folder += "/ecwolf-tracker";
            mkdir(folder.c_str(), 0755);
            return folder + "/position.json";
        }
#endif
        return "";
    }

    // The file's name. Looked up once.
    inline const std::string &FilePath()
    {
        static std::string path;
        if(path.empty())
        {
            const char *fromEnvironment = std::getenv("ECWOLF_TRACKER_FILE");
            if(fromEnvironment && *fromEnvironment)
                path = fromEnvironment;
            else
                path = UserFolderPath();
            if(path.empty())
                path = "ecwolf_position.json";
        }
        return path;
    }

    // Whole numbers are turned into text by hand, so a computer set to a language
    // that uses a decimal comma (or a thousands separator) still gets valid JSON.
    inline std::string Digits(long value)
    {
        if(value == 0)
            return "0";
        std::string text;
        while(value > 0)
        {
            text.insert(text.begin(), static_cast<char>('0' + (value % 10)));
            value /= 10;
        }
        return text;
    }

    // value with the given number of decimals, always with a full stop
    inline std::string Number(double value, int decimals)
    {
        long scale = 1;
        for(int i = 0; i < decimals; ++i)
            scale *= 10;

        bool negative = value < 0;
        if(negative)
            value = -value;
        long scaled = static_cast<long>(value * static_cast<double>(scale) + 0.5);

        std::string text = Digits(scaled / scale);
        if(decimals > 0)
        {
            std::string fraction = Digits(scaled % scale);
            while(static_cast<int>(fraction.size()) < decimals)
                fraction.insert(fraction.begin(), '0');
            text += "." + fraction;
        }
        if(negative && scaled != 0)
            text = "-" + text;
        return text;
    }

    // Only letters, digits and underscores are kept, so the name can't break the JSON.
    inline std::string SafeName(const char *name)
    {
        std::string safe;
        for(const char *c = name ? name : ""; *c; ++c)
        {
            bool ok = (*c >= 'A' && *c <= 'Z') || (*c >= 'a' && *c <= 'z') || (*c >= '0' && *c <= '9') || *c == '_';
            safe += ok ? *c : '_';
        }
        return safe;
    }

    // The secret walls pushed on this level so far, as the tile each one started in
    inline std::vector< std::pair<int, int> > &PushedWalls()
    {
        static std::vector< std::pair<int, int> > walls;
        return walls;
    }

    // Call this when a secret wall starts to move; tileX and tileY are the tile it started in.
    inline void PushwallStarted(int tileX, int tileY)
    {
        std::vector< std::pair<int, int> > &walls = PushedWalls();
        for(std::size_t i = 0; i < walls.size(); ++i)
        {
            if(walls[i].first == tileX && walls[i].second == tileY)
                return;
        }
        if(walls.size() < 500)
            walls.push_back(std::make_pair(tileX, tileY));
    }

    // A scanner goes through the level's secret walls (done by ECWolf's own code, which this header
    // knows nothing about). It adds the tile of every secret wall that has been used to "used", and
    // the tile of every one not used yet to "unused".
    typedef void (*ScanFunction)(std::vector< std::pair<int, int> > &used, std::vector< std::pair<int, int> > &unused);

    inline ScanFunction &Scanner()
    {
        static ScanFunction scanner = 0;
        return scanner;
    }

    inline void SetScanner(ScanFunction scanner)
    {
        Scanner() = scanner;
    }

    // Brings the list of pushed walls in line with what the level itself says
    inline void ApplyScan()
    {
        if(!Scanner())
            return;

        std::vector< std::pair<int, int> > used;
        std::vector< std::pair<int, int> > unused;
        Scanner()(used, unused);

        // a wall the level says hasn't been used yet isn't pushed (for example, a saved game from before it was pushed was loaded)
        std::vector< std::pair<int, int> > &walls = PushedWalls();
        for(std::size_t i = walls.size(); i-- > 0;)
        {
            for(std::size_t j = 0; j < unused.size(); ++j)
            {
                if(walls[i] == unused[j])
                {
                    walls.erase(walls.begin() + i);
                    break;
                }
            }
        }

        // and a wall it says has been used is pushed
        for(std::size_t k = 0; k < used.size(); ++k)
            PushwallStarted(used[k].first, used[k].second);
    }

    // Writes the file. "counts" is either null, or six numbers: kills, kill total, secrets,
    // secret total, treasure, treasure total.
    inline void WriteFile(const char *mapName, double tileX, double tileY, double angleDegrees, long tic, const long *counts)
    {
        static bool wroteBefore = false;
        static long lastTic = 0;
        static std::string lastMap;

        // a new level (or the same level started again) begins with no secret walls pushed
        std::string safeMap = SafeName(mapName);
        if(safeMap != lastMap || (wroteBefore && tic < lastTic))
        {
            PushedWalls().clear();
            lastMap = safeMap;
        }

        if(wroteBefore && tic >= lastTic && tic - lastTic < 7)
            return;
        wroteBefore = true;
        lastTic = tic;

        ApplyScan();

        double angle = std::fmod(angleDegrees, 360.0);
        if(angle < 0)
            angle += 360.0;

        std::string text = "{\"map\":\"" + SafeName(mapName) + "\",\"x\":" + Number(tileX, 3) +
                           ",\"y\":" + Number(tileY, 3) + ",\"angle\":" + Number(angle, 1) +
                           ",\"tics\":" + Digits(tic < 0 ? 0 : tic);
        if(counts)
        {
            static const char *const names[6] = {"kills", "killTotal", "secrets", "secretTotal", "treasure", "treasureTotal"};
            for(int i = 0; i < 6; ++i)
                text += std::string(",\"") + names[i] + "\":" + Digits(counts[i] < 0 ? 0 : counts[i]);
        }
        text += ",\"pushed\":[";
        const std::vector< std::pair<int, int> > &walls = PushedWalls();
        for(std::size_t i = 0; i < walls.size(); ++i)
        {
            if(i > 0)
                text += ",";
            text += "[" + Digits(walls[i].first < 0 ? 0 : walls[i].first) + "," + Digits(walls[i].second < 0 ? 0 : walls[i].second) + "]";
        }
        text += "]}\n";

        // Write a temporary file and swap it in, so the reader never sees half a file.
        const std::string &path = FilePath();
        std::string temporary = path + ".tmp";
        std::FILE *file = std::fopen(temporary.c_str(), "wb");
        if(!file)
            return;
        std::fwrite(text.data(), 1, text.size(), file);
        std::fclose(file);
        std::remove(path.c_str());   // Windows won't rename over an existing file
        std::rename(temporary.c_str(), path.c_str());
    }

    // Call this as often as you like, for example every game tic. "tic" is the game's
    // own tic counter (70 per second); the file is written about every 7th tic, which
    // is ten times a second. A tic counter that goes back to zero (a new level)
    // writes straight away.
    inline void Write(const char *mapName, double tileX, double tileY, double angleDegrees, long tic)
    {
        WriteFile(mapName, tileX, tileY, angleDegrees, tic, 0);
    }

    // The same, and the level's kill, secret and treasure counts go in the file too.
    inline void Write(const char *mapName, double tileX, double tileY, double angleDegrees, long tic,
                      long kills, long killTotal, long secrets, long secretTotal, long treasure, long treasureTotal)
    {
        long counts[6] = {kills, killTotal, secrets, secretTotal, treasure, treasureTotal};
        WriteFile(mapName, tileX, tileY, angleDegrees, tic, counts);
    }
}

#endif
