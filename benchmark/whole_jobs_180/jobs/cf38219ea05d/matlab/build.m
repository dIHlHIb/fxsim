function mdl = build()
% Builds (in memory, unsaved) the drift/chatter splitter model and returns its name.
%
% Derivation (inputs are words w = value*2^6, value in mm, x = current, z = previous):
%   bed    = (x+z)/2, F = meanBits-5  = 3  -> code = floor(8*bed + 1/2)   = floor(4*(x+z) + 1/2)
%   chatter= (x-z)/2, F = detailBits-5 = 4 -> code = floor(16*chat + 1/2) = floor(8*(x-z) + 1/2)
% Rounding error per band is at most half a step: 1/16 mm (bed) + 1/32 mm (chatter) = 3/32 mm.
% Cost is always meanBits + detailBits = 8 + 9 = 17 bits.
% All intermediate values are exact in double precision (multiples of 2^-6 scaled by 4 or 8).

mdl = 'slideSplit';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.03125');

T = '0.03125';
B = @(n) [mdl '/' n];
LIB_IN  = 'simulink/Sources/In1';
LIB_OUT = 'simulink/Sinks/Out1';
LIB_CONV = 'simulink/Signal Attributes/Data Type Conversion';
LIB_DLY = 'simulink/Discrete/Unit Delay';
LIB_SUM = 'simulink/Math Operations/Sum';
LIB_GAIN = 'simulink/Math Operations/Gain';
LIB_BIAS = 'simulink/Math Operations/Bias';
LIB_RND = 'simulink/Math Operations/Rounding Function';
LIB_CONST = 'simulink/Sources/Constant';

% ---- root inport
add_block(LIB_IN, B('travel'), 'Position', [30 100 60 114]);
set_param(B('travel'), 'Port', '1', 'OutDataTypeStr', 'fixdt(1,12,6)', ...
    'PortDimensions', '1', 'SampleTime', T);

% travel to double (exact)
add_block(LIB_CONV, B('toDoubleX'), 'Position', [100 95 140 120]);
set_param(B('toDoubleX'), 'OutDataTypeStr', 'double');

% previous input z
add_block(LIB_DLY, B('zPrev'), 'Position', [100 160 140 190]);
set_param(B('zPrev'), 'InitialCondition', '0', 'SampleTime', T);

% bed: x+z, *4, +1/2, floor
add_block(LIB_SUM, B('sumXZ'), 'Position', [200 60 230 90]);
set_param(B('sumXZ'), 'Inputs', '++');
add_block(LIB_GAIN, B('gainBed'), 'Position', [270 60 300 90]);
set_param(B('gainBed'), 'Gain', '4');
add_block(LIB_BIAS, B('biasBed'), 'Position', [330 60 360 90]);
set_param(B('biasBed'), 'Bias', '0.5');
add_block(LIB_RND, B('floorBed'), 'Position', [390 60 420 90]);
set_param(B('floorBed'), 'Operator', 'floor');
add_block(LIB_CONV, B('bedCode'), 'Position', [450 60 490 90]);
set_param(B('bedCode'), 'OutDataTypeStr', 'fixdt(1,12,0)');

% chatter: x-z, *8, +1/2, floor
add_block(LIB_SUM, B('sumXmZ'), 'Position', [200 170 230 200]);
set_param(B('sumXmZ'), 'Inputs', '+-');
add_block(LIB_GAIN, B('gainChat'), 'Position', [270 170 300 200]);
set_param(B('gainChat'), 'Gain', '8');
add_block(LIB_BIAS, B('biasChat'), 'Position', [330 170 360 200]);
set_param(B('biasChat'), 'Bias', '0.5');
add_block(LIB_RND, B('floorChat'), 'Position', [390 170 420 200]);
set_param(B('floorChat'), 'Operator', 'floor');
add_block(LIB_CONV, B('chatCode'), 'Position', [450 170 490 200]);
set_param(B('chatCode'), 'OutDataTypeStr', 'fixdt(1,12,0)');

% header constants: bed width 8 bits (F=3), chatter width 9 bits (F=4)
add_block(LIB_CONST, B('meanBitsConst'), 'Position', [450 250 490 270]);
set_param(B('meanBitsConst'), 'Value', '8', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', T);
add_block(LIB_CONST, B('detailBitsConst'), 'Position', [450 290 490 310]);
set_param(B('detailBitsConst'), 'Value', '9', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', T);

% ---- root outports (order 1..4 = meanBits, detailBits, bed, chatter)
add_block(LIB_OUT, B('meanBits'), 'Position', [560 240 590 260]);
set_param(B('meanBits'), 'Port', '1', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'PortDimensions', '1', 'SampleTime', T);
add_block(LIB_OUT, B('detailBits'), 'Position', [560 280 590 300]);
set_param(B('detailBits'), 'Port', '2', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'PortDimensions', '1', 'SampleTime', T);
add_block(LIB_OUT, B('bed'), 'Position', [560 60 590 80]);
set_param(B('bed'), 'Port', '3', 'OutDataTypeStr', 'fixdt(1,12,0)', ...
    'PortDimensions', '1', 'SampleTime', T);
add_block(LIB_OUT, B('chatter'), 'Position', [560 170 590 190]);
set_param(B('chatter'), 'Port', '4', 'OutDataTypeStr', 'fixdt(1,12,0)', ...
    'PortDimensions', '1', 'SampleTime', T);

% ---- wiring
add_line(mdl, 'travel/1', 'toDoubleX/1');
add_line(mdl, 'toDoubleX/1', 'zPrev/1');
add_line(mdl, 'toDoubleX/1', 'sumXZ/1');
add_line(mdl, 'toDoubleX/1', 'sumXmZ/1');
add_line(mdl, 'zPrev/1', 'sumXZ/2');
add_line(mdl, 'zPrev/1', 'sumXmZ/2');

add_line(mdl, 'sumXZ/1', 'gainBed/1');
add_line(mdl, 'gainBed/1', 'biasBed/1');
add_line(mdl, 'biasBed/1', 'floorBed/1');
add_line(mdl, 'floorBed/1', 'bedCode/1');
add_line(mdl, 'bedCode/1', 'bed/1');

add_line(mdl, 'sumXmZ/1', 'gainChat/1');
add_line(mdl, 'gainChat/1', 'biasChat/1');
add_line(mdl, 'biasChat/1', 'floorChat/1');
add_line(mdl, 'floorChat/1', 'chatCode/1');
add_line(mdl, 'chatCode/1', 'chatter/1');

add_line(mdl, 'meanBitsConst/1', 'meanBits/1');
add_line(mdl, 'detailBitsConst/1', 'detailBits/1');
end
