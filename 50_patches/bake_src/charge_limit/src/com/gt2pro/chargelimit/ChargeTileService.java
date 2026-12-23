package com.gt2pro.chargelimit;

import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

public class ChargeTileService extends TileService {
    @Override
    public void onStartListening() {
        super.onStartListening();
        updateTile();
    }

    @Override
    public void onClick() {
        super.onClick();
        ChargeLimitStore.setLimit(this, ChargeLimitStore.nextLimit(this));
        updateTile();
    }

    private void updateTile() {
        Tile tile = getQsTile();
        if (tile == null) {
            return;
        }
        int limit = ChargeLimitStore.getLimit(this);
        tile.setState(limit > 0 ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
        tile.setLabel("Charge limit");
        if (Build.VERSION.SDK_INT >= 29) {
            tile.setSubtitle(limit > 0 ? limit + "%" : "Off");
            tile.setContentDescription("Charge limit " + (limit > 0 ? limit + "%" : "off"));
        }
        tile.updateTile();
    }
}
