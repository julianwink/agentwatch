#pragma once
#include <stdint.h>

#include "lgfx_board.h"
#include "model.h"

// Full redraw of the 320x170 screen into spr. Pure drawing: time comes only from nowMs.
void renderFrame(LGFX_Sprite& spr, const Model& m, uint32_t nowMs);
