function modelName = build()
% Mountain repeater input selector.
% Builds the model in memory with ordinary Simulink blocks and returns its name.
%
% Stored words: fixdt(1,9,4) value = word/16; fixdt(0,4,1) value = word/2.
% Usable receiver: value >= -12 dB, i.e. word >= -192.
% Valley chosen when both usable and Valley - Ridge >= 1.25 dB, i.e. difference word >= 20.
% Route decoded codes: 0 none, 1 Ridge, 2 Valley.  Quality: chosen word, or -16 dB (-256) if none.

modelName = 'repeater_input_selector';
if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);
load_system(modelName);

set_param(modelName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StartTime', '0', 'StopTime', '10');

T = '0.0625';
tIn  = 'fixdt(1,9,4)';
tRt  = 'fixdt(0,4,1)';
tDif = 'fixdt(1,11,4)';

% Root inports
inR = addB(modelName, 'simulink/Sources/In1', 'Ridge', [20 60 50 74]);
set_param(inR, 'Port', '1', 'OutDataTypeStr', tIn, 'PortDimensions', '1', 'SampleTime', T);
inV = addB(modelName, 'simulink/Sources/In1', 'Valley', [20 220 50 234]);
set_param(inV, 'Port', '2', 'OutDataTypeStr', tIn, 'PortDimensions', '1', 'SampleTime', T);

% Usability tests (exact value comparisons)
okR = addB(modelName, 'simulink/Logic and Bit Operations/Compare To Constant', 'RidgeUsable', [100 50 160 80]);
set_param(okR, 'relop', '>=', 'const', '-12');
okV = addB(modelName, 'simulink/Logic and Bit Operations/Compare To Constant', 'ValleyUsable', [100 210 160 240]);
set_param(okV, 'relop', '>=', 'const', '-12');

% Difference Valley - Ridge (exact, full-precision type)
dif = addB(modelName, 'simulink/Math Operations/Add', 'Diff', [100 120 130 160]);
set_param(dif, 'Inputs', '+-', 'OutDataTypeStr', tDif);
difOk = addB(modelName, 'simulink/Logic and Bit Operations/Compare To Constant', 'DiffAtLeast125', [170 120 230 150]);
set_param(difOk, 'relop', '>=', 'const', '1.25');

% Logic: valleySel = ValleyUsable & (~RidgeUsable | Diff>=1.25)
nR = addB(modelName, 'simulink/Logic and Bit Operations/Logical Operator', 'NotRidgeUsable', [200 40 230 70]);
set_param(nR, 'Operator', 'NOT');
orV = addB(modelName, 'simulink/Logic and Bit Operations/Logical Operator', 'OrCond', [260 110 290 140]);
set_param(orV, 'Operator', 'OR', 'Inputs', '2');
andV = addB(modelName, 'simulink/Logic and Bit Operations/Logical Operator', 'ValleySel', [320 200 350 230]);
set_param(andV, 'Operator', 'AND', 'Inputs', '2');
% RidgeSel = RidgeUsable & ~ValleySel
nV = addB(modelName, 'simulink/Logic and Bit Operations/Logical Operator', 'NotValleySel', [380 60 410 90]);
set_param(nV, 'Operator', 'NOT');
andR = addB(modelName, 'simulink/Logic and Bit Operations/Logical Operator', 'RidgeSel', [440 60 470 90]);
set_param(andR, 'Operator', 'AND', 'Inputs', '2');

% Route: ValleySel ? 2 : (RidgeSel ? 1 : 0)
cV2 = addB(modelName, 'simulink/Sources/Constant', 'RouteValley', [400 300 430 320]);
set_param(cV2, 'Value', '2', 'OutDataTypeStr', tRt, 'SampleTime', '-1');
cR1 = addB(modelName, 'simulink/Sources/Constant', 'RouteRidge', [400 360 430 380]);
set_param(cR1, 'Value', '1', 'OutDataTypeStr', tRt, 'SampleTime', '-1');
cN0 = addB(modelName, 'simulink/Sources/Constant', 'RouteNone', [400 420 430 440]);
set_param(cN0, 'Value', '0', 'OutDataTypeStr', tRt, 'SampleTime', '-1');
swRi = addB(modelName, 'simulink/Signal Routing/Switch', 'SwRouteRidge', [480 350 510 390]);

swRt = addB(modelName, 'simulink/Signal Routing/Switch', 'SwRoute', [540 300 570 340]);


% Quality: ValleySel ? Valley : (RidgeSel ? Ridge : -16)
cNone = addB(modelName, 'simulink/Sources/Constant', 'QualityNone', [400 480 430 500]);
set_param(cNone, 'Value', '-16', 'OutDataTypeStr', tIn, 'SampleTime', '-1');
swQi = addB(modelName, 'simulink/Signal Routing/Switch', 'SwQualityRidge', [480 470 510 510]);

swQ = addB(modelName, 'simulink/Signal Routing/Switch', 'SwQuality', [540 430 570 470]);


% Root outports
outRoute = addB(modelName, 'simulink/Sinks/Out1', 'Route', [640 310 670 330]);
set_param(outRoute, 'Port', '1', 'OutDataTypeStr', tRt, 'PortDimensions', '1', 'SampleTime', T);
outQ = addB(modelName, 'simulink/Sinks/Out1', 'Quality', [640 440 670 460]);
set_param(outQ, 'Port', '2', 'OutDataTypeStr', tIn, 'PortDimensions', '1', 'SampleTime', T);

% Wiring
add_line(modelName, 'Ridge/1', 'RidgeUsable/1');
add_line(modelName, 'Valley/1', 'ValleyUsable/1');
add_line(modelName, 'Valley/1', 'Diff/1');
add_line(modelName, 'Ridge/1', 'Diff/2');
add_line(modelName, 'Diff/1', 'DiffAtLeast125/1');
add_line(modelName, 'RidgeUsable/1', 'NotRidgeUsable/1');
add_line(modelName, 'NotRidgeUsable/1', 'OrCond/1');
add_line(modelName, 'DiffAtLeast125/1', 'OrCond/2');
add_line(modelName, 'ValleyUsable/1', 'ValleySel/1');
add_line(modelName, 'OrCond/1', 'ValleySel/2');
add_line(modelName, 'ValleySel/1', 'NotValleySel/1');
add_line(modelName, 'RidgeUsable/1', 'RidgeSel/1');
add_line(modelName, 'NotValleySel/1', 'RidgeSel/2');

add_line(modelName, 'ValleySel/1', 'SwRoute/2');
add_line(modelName, 'RouteValley/1', 'SwRoute/1');
add_line(modelName, 'RidgeSel/1', 'SwRouteRidge/2');
add_line(modelName, 'RouteRidge/1', 'SwRouteRidge/1');
add_line(modelName, 'RouteNone/1', 'SwRouteRidge/3');
add_line(modelName, 'SwRouteRidge/1', 'SwRoute/3');
add_line(modelName, 'SwRoute/1', 'Route/1');

add_line(modelName, 'ValleySel/1', 'SwQuality/2');
add_line(modelName, 'Valley/1', 'SwQuality/1');
add_line(modelName, 'RidgeSel/1', 'SwQualityRidge/2');
add_line(modelName, 'Ridge/1', 'SwQualityRidge/1');
add_line(modelName, 'QualityNone/1', 'SwQualityRidge/3');
add_line(modelName, 'SwQualityRidge/1', 'SwQuality/3');
add_line(modelName, 'SwQuality/1', 'Quality/1');
end

function blk = addB(mdl, libPath, name, pos)
blk = [mdl '/' name];
add_block(libPath, blk, 'Position', pos, 'MakeNameUnique', 'off');
end
