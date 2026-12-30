function mdl = build()
% Bidirectional load pin scaler.
% Chosen widths: g = 11 (gainUsed register, fixdt(1,13,11) -> 9 frac bits,
% gain code 705, carrier word 2820), y = 13 (force register, fixdt(1,15,8)
% -> 6 frac bits). g+y = 24.
% Force code c = round_half_up(v * 705/8 ) with v in mV (v = bridge word/32),
% i.e. c = floor(w*705/256 + 1/2) in units of 1/64 N, saturated to 13-bit code.
mdl = 'bridge_load_pin_scaler';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10');

% Root input
inB = [mdl '/bridge'];
add_block('simulink/Sources/In1', inB, 'Position', [30 60 60 74]);
set_param(inB, 'OutDataTypeStr', 'fixdt(1,12,5)', 'SampleTime', '0.25', ...
    'PortDimensions', '1', 'Port', '1');

% Math chain on exact doubles
dtcIn = [mdl '/to_double'];
add_block('simulink/Signal Attributes/Data Type Conversion', dtcIn, 'Position', [100 55 150 80]);
set_param(dtcIn, 'OutDataTypeStr', 'double');

gScale = [mdl '/scale_705_8'];
add_block('simulink/Math Operations/Gain', gScale, 'Position', [190 55 250 80]);
set_param(gScale, 'Gain', '705/8');

bias = [mdl '/half_up'];
add_block('simulink/Math Operations/Bias', bias, 'Position', [290 55 340 80]);
set_param(bias, 'Bias', '0.5');

flr = [mdl '/floor'];
add_block('simulink/Math Operations/Rounding Function', flr, 'Position', [380 55 430 80]);
set_param(flr, 'Operator', 'floor');

sat = [mdl '/code_limits'];
add_block('simulink/Discontinuities/Saturation', sat, 'Position', [470 55 520 80]);
set_param(sat, 'UpperLimit', '4095', 'LowerLimit', '-4096');

gUnit = [mdl '/code_to_N'];
add_block('simulink/Math Operations/Gain', gUnit, 'Position', [560 55 620 80]);
set_param(gUnit, 'Gain', '1/64');

dtcForce = [mdl '/force_fmt'];
add_block('simulink/Signal Attributes/Data Type Conversion', dtcForce, 'Position', [660 55 720 80]);
set_param(dtcForce, 'OutDataTypeStr', 'fixdt(1,15,8)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');

outF = [mdl '/force'];
add_block('simulink/Sinks/Out1', outF, 'Position', [770 60 800 74]);
set_param(outF, 'SampleTime', '0.25', 'Port', '1');

% Constant outputs
cGain = [mdl '/gain_const'];
add_block('simulink/Sources/Constant', cGain, 'Position', [560 140 620 170]);
set_param(cGain, 'Value', '2820/2048', 'SampleTime', '0.25', ...
    'OutDataTypeStr', 'fixdt(1,13,11)');
outG = [mdl '/gainUsed'];
add_block('simulink/Sinks/Out1', outG, 'Position', [770 145 800 159]);
set_param(outG, 'SampleTime', '0.25', 'Port', '2');

cFirst = [mdl '/firstBits_const'];
add_block('simulink/Sources/Constant', cFirst, 'Position', [560 220 620 250]);
set_param(cFirst, 'Value', '11', 'SampleTime', '0.25', ...
    'OutDataTypeStr', 'fixdt(1,8,2)');
outFB = [mdl '/firstBits'];
add_block('simulink/Sinks/Out1', outFB, 'Position', [770 225 800 239]);
set_param(outFB, 'SampleTime', '0.25', 'Port', '3');

cSecond = [mdl '/secondBits_const'];
add_block('simulink/Sources/Constant', cSecond, 'Position', [560 300 620 330]);
set_param(cSecond, 'Value', '13', 'SampleTime', '0.25', ...
    'OutDataTypeStr', 'fixdt(1,8,2)');
outSB = [mdl '/secondBits'];
add_block('simulink/Sinks/Out1', outSB, 'Position', [770 305 800 319]);
set_param(outSB, 'SampleTime', '0.25', 'Port', '4');

% Wiring
chain = {inB, dtcIn, gScale, bias, flr, sat, gUnit, dtcForce, outF};
for k = 1:numel(chain)-1
    add_line(mdl, [get_param(chain{k}, 'Name') '/1'], [get_param(chain{k+1}, 'Name') '/1']);
end
add_line(mdl, 'gain_const/1', 'gainUsed/1');
add_line(mdl, 'firstBits_const/1', 'firstBits/1');
add_line(mdl, 'secondBits_const/1', 'secondBits/1');
end
