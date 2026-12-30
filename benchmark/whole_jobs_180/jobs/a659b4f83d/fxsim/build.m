function modelName = build()
% BUILD  Two-lane motion pickup channel with a limited delay store.
%   Lane 1 (curvature / tilt rejection): retained readings of Travel(1) are
%   floored to 8 bits (fixdt(1,8,3), step 2^-3 mm). Lane 2 (rapid travel
%   change): Travel(2) is floored to 10 bits (fixdt(1,10,5), step 2^-5 mm).
%   Delay store: p, q (lane 1, 8 bits each) and r (lane 2, 10 bits) = 26 bits.
%   Detail = [(x - 2p + q)/4, (y - r)/2] on the fixdt(1,13,8) grid.
%   Memory = [p, q, r] (previous retained readings). Bits = [8, 10].
%   Sample period 0.0078125 s, fixed-step discrete. Returns the model name.

modelName = 'rail_pickup_distortion';
Ts = '0.0078125';
A = 8; B = 10;                         % retained widths, lane 1 and lane 2
FA = A - 5; FB = B - 5;                % fraction bits of the retained readings
Wt = 'fixdt(1,11,6)';                  % Travel / Memory word type

if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);
set_param(modelName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'SaveOutput', 'on', 'SaveTime', 'on');

% root inport: Travel, two elements
addBlk(modelName, 'simulink/Sources/In1', 'Travel', ...
    'SampleTime', Ts, 'PortDimensions', '2', 'OutDataTypeStr', Wt, 'Interpolate', 'off');
addBlk(modelName, 'simulink/Signal Routing/Demux', 'dm', 'Outputs', '2');
addLn(modelName, 'Travel/1', 'dm/1');

% retained readings (rounded down toward minus infinity)
addBlk(modelName, 'simulink/Signal Attributes/Data Type Conversion', 'rx', ...
    'OutDataTypeStr', sprintf('fixdt(1,%d,%d)', A, FA), 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
addBlk(modelName, 'simulink/Signal Attributes/Data Type Conversion', 'ry', ...
    'OutDataTypeStr', sprintf('fixdt(1,%d,%d)', B, FB), 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
addLn(modelName, 'dm/1', 'rx/1');
addLn(modelName, 'dm/2', 'ry/1');

% delay store: p = lane 1 one tick ago, q = two ticks ago, r = lane 2 one tick ago
addBlk(modelName, 'simulink/Discrete/Unit Delay', 'p', 'InitialCondition', '0');
addBlk(modelName, 'simulink/Discrete/Unit Delay', 'q', 'InitialCondition', '0');
addBlk(modelName, 'simulink/Discrete/Unit Delay', 'r', 'InitialCondition', '0');
addLn(modelName, 'rx/1', 'p/1');
addLn(modelName, 'p/1', 'q/1');
addLn(modelName, 'ry/1', 'r/1');

% Detail lane 1 = (x - 2p + q) / 4
addBlk(modelName, 'simulink/Math Operations/Sum', 'S1', 'Inputs', '+--+', ...
    'AccumDataTypeStr', 'fixdt(1,16,8)', 'OutDataTypeStr', 'fixdt(1,16,8)');
addBlk(modelName, 'simulink/Math Operations/Gain', 'D1', 'Gain', '0.25', ...
    'ParamDataTypeStr', 'fixdt(1,8,7)', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor');
addLn(modelName, 'dm/1', 'S1/1');
addLn(modelName, 'p/1', 'S1/2');
addLn(modelName, 'p/1', 'S1/3');
addLn(modelName, 'q/1', 'S1/4');
addLn(modelName, 'S1/1', 'D1/1');

% Detail lane 2 = (y - r) / 2
addBlk(modelName, 'simulink/Math Operations/Sum', 'S2', 'Inputs', '+-', ...
    'AccumDataTypeStr', 'fixdt(1,16,8)', 'OutDataTypeStr', 'fixdt(1,16,8)');
addBlk(modelName, 'simulink/Math Operations/Gain', 'D2', 'Gain', '0.5', ...
    'ParamDataTypeStr', 'fixdt(1,8,7)', 'OutDataTypeStr', 'fixdt(1,13,8)', 'RndMeth', 'Floor');
addLn(modelName, 'dm/2', 'S2/1');
addLn(modelName, 'r/1', 'S2/2');
addLn(modelName, 'S2/1', 'D2/1');

% root outport Detail
addBlk(modelName, 'simulink/Signal Routing/Mux', 'MuxDetail', 'Inputs', '2');
addLn(modelName, 'D1/1', 'MuxDetail/1');
addLn(modelName, 'D2/1', 'MuxDetail/2');
addBlk(modelName, 'simulink/Sinks/Out1', 'Detail');
addLn(modelName, 'MuxDetail/1', 'Detail/1');

% Memory = [p, q, r] as fixdt(1,11,6)
addBlk(modelName, 'simulink/Signal Attributes/Data Type Conversion', 'mp', ...
    'OutDataTypeStr', Wt, 'RndMeth', 'Floor');
addBlk(modelName, 'simulink/Signal Attributes/Data Type Conversion', 'mq', ...
    'OutDataTypeStr', Wt, 'RndMeth', 'Floor');
addBlk(modelName, 'simulink/Signal Attributes/Data Type Conversion', 'mr', ...
    'OutDataTypeStr', Wt, 'RndMeth', 'Floor');
addLn(modelName, 'p/1', 'mp/1');
addLn(modelName, 'q/1', 'mq/1');
addLn(modelName, 'r/1', 'mr/1');
addBlk(modelName, 'simulink/Signal Routing/Mux', 'MuxMemory', 'Inputs', '3');
addLn(modelName, 'mp/1', 'MuxMemory/1');
addLn(modelName, 'mq/1', 'MuxMemory/2');
addLn(modelName, 'mr/1', 'MuxMemory/3');
addBlk(modelName, 'simulink/Sinks/Out1', 'Memory');
addLn(modelName, 'MuxMemory/1', 'Memory/1');

% Bits = [a, b], sampled every tick (constant blocks carry the period)
addBlk(modelName, 'simulink/Sources/Constant', 'cA', 'Value', num2str(A), ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);
addBlk(modelName, 'simulink/Sources/Constant', 'cB', 'Value', num2str(B), ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts);
addBlk(modelName, 'simulink/Signal Routing/Mux', 'MuxBits', 'Inputs', '2');
addLn(modelName, 'cA/1', 'MuxBits/1');
addLn(modelName, 'cB/1', 'MuxBits/2');
addBlk(modelName, 'simulink/Sinks/Out1', 'Bits');
addLn(modelName, 'MuxBits/1', 'Bits/1');
end

function addBlk(m, src, name, varargin)
add_block(src, [m '/' name], varargin{:});
end

function addLn(m, src, dst)
add_line(m, src, dst, 'autorouting', 'off');
end
