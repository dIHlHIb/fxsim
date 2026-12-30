function mdl = build()
%BUILD  Bridge pressure packet: B = 10 bits, F = 4 places.
%   Stored bridge word w (fixdt(1,12,7)) gives x = w/128 mV.
%   P = 13/8*x - 3/8 kPa, so P*2^F = 26*x - 6 for F = 4.
%   packet = clip(floor(26*x - 6 + 1/2), -2^(B-1), 2^(B-1)-1)
%          = clip(floor(26*x - 5.5), -512, 511)   (round half up)
%   Pure combinational graph: no delays, no latency.

B = 10;
F = 4;
Ts = 0.25;

mdl = 'bridge_packet';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'Solver', 'FixedStepDiscrete', 'FixedStep', num2str(Ts), ...
    'SolverMode', 'SingleTasking');

% ---- root input -------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/bridge'], ...
    'Position', [30 60 60 74], ...
    'OutDataTypeStr', 'fixdt(1,12,7)', ...
    'PortDimensions', '1', 'SampleTime', num2str(Ts));

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/to_double'], ...
    'Position', [100 55 150 80], 'OutDataTypeStr', 'double');

add_block('simulink/Math Operations/Gain', [mdl '/scale_26'], ...
    'Position', [180 55 230 80], 'Gain', '26');

add_block('simulink/Math Operations/Bias', [mdl '/offset'], ...
    'Position', [260 55 310 80], 'Bias', '-(6-1/2)');

add_block('simulink/Math Operations/Rounding Function', [mdl '/floor'], ...
    'Position', [340 55 390 80], 'Operator', 'floor');

add_block('simulink/Discontinuities/Saturation', [mdl '/limit'], ...
    'Position', [420 55 470 80], ...
    'UpperLimit', num2str(2^(B-1)-1), 'LowerLimit', num2str(-2^(B-1)));

add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/packet_cast'], ...
    'Position', [500 55 550 80], 'OutDataTypeStr', 'fixdt(1,12,0)');

% ---- constants --------------------------------------------------------
add_block('simulink/Sources/Constant', [mdl '/bits_value'], ...
    'Position', [100 130 150 155], 'Value', num2str(B), ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', num2str(Ts));

add_block('simulink/Sources/Constant', [mdl '/places_value'], ...
    'Position', [100 190 150 215], 'Value', num2str(F), ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', num2str(Ts));

% ---- root outputs -----------------------------------------------------
add_block('simulink/Sinks/Out1', [mdl '/bits'], ...
    'Position', [600 125 630 140], 'Port', '1', 'SampleTime', num2str(Ts));
add_block('simulink/Sinks/Out1', [mdl '/places'], ...
    'Position', [600 185 630 200], 'Port', '2', 'SampleTime', num2str(Ts));
add_block('simulink/Sinks/Out1', [mdl '/packet'], ...
    'Position', [600 55 630 70], 'Port', '3', 'SampleTime', num2str(Ts));

% ---- wiring -----------------------------------------------------------
add_line(mdl, 'bridge/1', 'to_double/1');
add_line(mdl, 'to_double/1', 'scale_26/1');
add_line(mdl, 'scale_26/1', 'offset/1');
add_line(mdl, 'offset/1', 'floor/1');
add_line(mdl, 'floor/1', 'limit/1');
add_line(mdl, 'limit/1', 'packet_cast/1');
add_line(mdl, 'packet_cast/1', 'packet/1');
add_line(mdl, 'bits_value/1', 'bits/1');
add_line(mdl, 'places_value/1', 'places/1');

end
