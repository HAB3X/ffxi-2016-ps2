-- FFXI 2016 release: a brand-new character of every nation enters its starting town.
-- A player reported "The map server stopped" the moment a new character entered the world
-- (San d'Oria and Windurst, two accounts), on a map server built from source by Setup.
-- This walks the same first-login path: no playtime yet, so the opening cutscene and every
-- module's login hook run.
describe('FFXI 2016 new character', function()
    local starts =
    {
        { name = 'San d\'Oria', nation = xi.nation.SANDORIA, zones = { xi.zone.SOUTHERN_SAN_DORIA, xi.zone.NORTHERN_SAN_DORIA } },
        { name = 'Bastok',      nation = xi.nation.BASTOK,   zones = { xi.zone.BASTOK_MINES, xi.zone.BASTOK_MARKETS, xi.zone.PORT_BASTOK } },
        { name = 'Windurst',    nation = xi.nation.WINDURST, zones = { xi.zone.WINDURST_WATERS, xi.zone.WINDURST_WALLS, xi.zone.PORT_WINDURST, xi.zone.WINDURST_WOODS } },
    }

    for _, start in ipairs(starts) do
        for i, zone in ipairs(start.zones) do
            it(string.format('enters %s (zone %d) on first login', start.name, zone), function()
                -- races 1..8 in turn, so each nation also covers several races
                local player = xi.test.world:spawnPlayer({ zone = xi.zone.GM_HOME, new = true, race = ((zone + i) % 8) + 1 })
                player:setNation(start.nation)

                player:gotoZone(zone)
                xi.test.world:tick()
                xi.test.world:skipTime(10)
                xi.test.world:tick()

                assert(player:getZoneID() == zone, string.format('expected zone %d, got %d', zone, player:getZoneID()))
            end)
        end
    end
end)
