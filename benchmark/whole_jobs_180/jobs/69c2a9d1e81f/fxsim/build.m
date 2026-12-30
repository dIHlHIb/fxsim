function mdl = build()
%BUILD  Spindle impact envelope model (three lanes, one per axis).
%   Returns the name of the loaded Simulink model. No arguments, no stimulus.
%
%   Per lane, with v the velocity and ind the reported impact:
%     new  = max(0, |v - v_prev| - 0.375)
%     ret  = floor(0.75 * ind_prev, to a multiple of 1/32)
%     out  = max(new, ret)
%   Velocity and indication are held in Unit Delays with initial value 0.
%   All arithmetic is exact: the internal type fixdt(1,17,5) holds every
%   difference and sum of two inputs in [-8, 8] on the 1/32 grid, and the
%   only rounding is the stated floor to 1/32 of the retained value.

mdl = 'impact_envelope';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);   % keep loaded: the caller runs it

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.015625');

IO = 'fixdt(1,16,5)';    % ports and stored state
W  = 'fixdt(1,17,5)';    % internal: exact difference, sum and maximum
T  = '0.015625';

% root ports
add_block('simulink/Sources/In1', [mdl '/vibration'], ...
    'OutDataTypeStr', IO, 'PortDimensions', '3', 'SampleTime', T);
add_block('simulink/Sinks/Out1', [mdl '/impact']);

% velocity memory and difference
add_block('simulink/Discrete/Unit Delay', [mdl '/vprev'], ...
    'InitialCondition', '[0 0 0]', 'SampleTime', T);
add_block('simulink/Math Operations/Sum', [mdl '/dif'], ...
    'Inputs', '+-', 'AccumDataTypeStr', W, 'OutDataTypeStr', W);
add_block('simulink/Math Operations/Abs', [mdl '/abs_dif'], ...
    'OutDataTypeStr', W);

% deadband: subtract 0.375, limit at zero
add_block('simulink/Sources/Constant', [mdl '/deadband'], ...
    'Value', '[0.375 0.375 0.375]', 'OutDataTypeStr', W, 'SampleTime', T);
add_block('simulink/Math Operations/Sum', [mdl '/less_deadband'], ...
    'Inputs', '+-', 'AccumDataTypeStr', W, 'OutDataTypeStr', W);
add_block('simulink/Discontinuities/Saturation', [mdl '/new_impact'], ...
    'UpperLimit', '2000', 'LowerLimit', '0', 'OutDataTypeStr', W);

% retained indication: previous output times 0.75, rounded down to 1/32
add_block('simulink/Discrete/Unit Delay', [mdl '/ind_prev'], ...
    'InitialCondition', '[0 0 0]', 'SampleTime', T);
add_block('simulink/Math Operations/Gain', [mdl '/retain_75'], ...
    'Gain', '0.75', 'ParamDataTypeStr', 'fixdt(1,8,2)', ...
    'OutDataTypeStr', 'fixdt(1,17,7)', 'RndMeth', 'Floor');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/retain_floor'], ...
    'OutDataTypeStr', W, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');

% larger of new and retained, then the reported impact
add_block('simulink/Math Operations/MinMax', [mdl '/larger'], ...
    'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', W);
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/impact_type'], ...
    'OutDataTypeStr', IO, 'RndMeth', 'Floor', 'SaturateOnIntegerOverflow', 'on');

% wiring
add_line(mdl, 'vibration/1', 'dif/1', 'autorouting', 'on');
add_line(mdl, 'vibration/1', 'vprev/1', 'autorouting', 'on');
add_line(mdl, 'vprev/1', 'dif/2', 'autorouting', 'on');
add_line(mdl, 'dif/1', 'abs_dif/1', 'autorouting', 'on');
add_line(mdl, 'abs_dif/1', 'less_deadband/1', 'autorouting', 'on');
add_line(mdl, 'deadband/1', 'less_deadband/2', 'autorouting', 'on');
add_line(mdl, 'less_deadband/1', 'new_impact/1', 'autorouting', 'on');
add_line(mdl, 'impact_type/1', 'ind_prev/1', 'autorouting', 'on');
add_line(mdl, 'ind_prev/1', 'retain_75/1', 'autorouting', 'on');
add_line(mdl, 'retain_75/1', 'retain_floor/1', 'autorouting', 'on');
add_line(mdl, 'new_impact/1', 'larger/1', 'autorouting', 'on');
add_line(mdl, 'retain_floor/1', 'larger/2', 'autorouting', 'on');
add_line(mdl, 'larger/1', 'impact_type/1', 'autorouting', 'on');
add_line(mdl, 'impact_type/1', 'impact/1', 'autorouting', 'on');

end
