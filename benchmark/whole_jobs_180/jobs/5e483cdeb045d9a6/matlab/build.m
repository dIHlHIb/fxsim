function mdl = build()
%BUILD Hydrophone range normalization model (discrete, combinational, no state).
%   pressure(lane) = round(count(lane)*k(span)) / 16 Pa, k(0)=24/25, k(1)=52/25
%   i.e. signed count * 3/50 or * 13/100 Pa, quantized once onto the 2^-4 grid
%   of fixdt(1,15,8)-compatible payload (10 bits, 4 fractional bits).
%   laneBits = 10 (total bits of the pressure field), 3 lanes, 1 copy each -> 30 bits.

mdl = 'hydro_range_norm';
Ts = '0.00390625';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '1');

% ---- root inports -------------------------------------------------------
addBlk('simulink/Sources/In1', [mdl '/samples'], [30 40 70 54]);
set_param([mdl '/samples'], 'OutDataTypeStr', 'fixdt(1,10,0)', ...
    'PortDimensions', '[3]', 'SampleTime', Ts);
addBlk('simulink/Sources/In1', [mdl '/span'], [30 170 70 184]);
set_param([mdl '/span'], 'OutDataTypeStr', 'fixdt(0,3,0)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% ---- arithmetic (double, exact rational gains, no state) -----------------
addBlk('simulink/Signal Attributes/Data Type Conversion', [mdl '/cnt_dbl'], [120 40 170 70]);
set_param([mdl '/cnt_dbl'], 'OutDataTypeStr', 'double');

addBlk('simulink/Signal Attributes/Data Type Conversion', [mdl '/span_dbl'], [120 170 170 200]);
set_param([mdl '/span_dbl'], 'OutDataTypeStr', 'double');

addBlk('simulink/Math Operations/Gain', [mdl '/gain_span0'], [210 30 260 60]);
set_param([mdl '/gain_span0'], 'Gain', '24/25', 'OutDataTypeStr', 'double', ...
    'ParamDataTypeStr', 'Inherit: Inherit via internal rule');

addBlk('simulink/Math Operations/Gain', [mdl '/gain_span1'], [210 75 260 105]);
set_param([mdl '/gain_span1'], 'Gain', '52/25', 'OutDataTypeStr', 'double', ...
    'ParamDataTypeStr', 'Inherit: Inherit via internal rule');

addBlk('simulink/Signal Routing/Switch', [mdl '/select'], [300 50 330 110]);
set_param([mdl '/select'], 'Criteria', 'u2 >= Threshold', 'Threshold', '0.5', ...
    'OutDataTypeStr', 'double');

addBlk('simulink/Math Operations/Rounding Function', [mdl '/round_nearest'], [370 60 420 100]);
set_param([mdl '/round_nearest'], 'Operator', 'ROUND');

addBlk('simulink/Math Operations/Gain', [mdl '/grid_scale'], [450 60 500 100]);
set_param([mdl '/grid_scale'], 'Gain', '1/16', 'OutDataTypeStr', 'double', ...
    'ParamDataTypeStr', 'Inherit: Inherit via internal rule');

addBlk('simulink/Signal Attributes/Data Type Conversion', [mdl '/to_pressure'], [530 60 580 100]);
set_param([mdl '/to_pressure'], 'OutDataTypeStr', 'fixdt(1,15,8)', ...
    'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');

% ---- frame width indicator (constant, 10 bits = (10,4) choice) -----------
addBlk('simulink/Sources/Constant', [mdl '/width_bits'], [450 160 500 185]);
set_param([mdl '/width_bits'], 'Value', '10', 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'SampleTime', Ts);

% ---- root outports -------------------------------------------------------
addBlk('simulink/Sinks/Out1', [mdl '/pressure'], [660 65 690 85]);
set_param([mdl '/pressure'], 'OutDataTypeStr', 'fixdt(1,15,8)', ...
    'PortDimensions', '[3]', 'SampleTime', Ts);
addBlk('simulink/Sinks/Out1', [mdl '/laneBits'], [600 160 630 180]);
set_param([mdl '/laneBits'], 'OutDataTypeStr', 'fixdt(0,6,0)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% ---- wiring --------------------------------------------------------------
add_line(mdl, 'samples/1', 'cnt_dbl/1', 'autorouting', 'on');
add_line(mdl, 'span/1', 'span_dbl/1', 'autorouting', 'on');
add_line(mdl, 'cnt_dbl/1', 'gain_span0/1', 'autorouting', 'on');
add_line(mdl, 'cnt_dbl/1', 'gain_span1/1', 'autorouting', 'on');
add_line(mdl, 'gain_span1/1', 'select/1', 'autorouting', 'on');
add_line(mdl, 'span_dbl/1', 'select/2', 'autorouting', 'on');
add_line(mdl, 'gain_span0/1', 'select/3', 'autorouting', 'on');
add_line(mdl, 'select/1', 'round_nearest/1', 'autorouting', 'on');
add_line(mdl, 'round_nearest/1', 'grid_scale/1', 'autorouting', 'on');
add_line(mdl, 'grid_scale/1', 'to_pressure/1', 'autorouting', 'on');
add_line(mdl, 'to_pressure/1', 'pressure/1', 'autorouting', 'on');
add_line(mdl, 'width_bits/1', 'laneBits/1', 'autorouting', 'on');
end

function addBlk(src, dst, pos)
add_block(src, dst, 'Position', pos, 'MakeNameUnique', 'off');
end
