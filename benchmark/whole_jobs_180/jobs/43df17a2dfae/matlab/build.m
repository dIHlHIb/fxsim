function mdlName = build()
% build  Coating dryer recipe model (combinational, 2 s fixed step, no memory).
%   Returns the name of the loaded Simulink model.
%
%   air  = bilinear interpolant of the air table, rounded to nearest 1/32 m/s   -> fixdt(0,8,5)
%   heat = bilinear interpolant of the heat table, rounded to nearest 1/64 degC -> fixdt(1,9,6)
%
%   Every legal input is a multiple of 1/64. The interpolants are therefore
%   multiples of 1/4096 with magnitude below 8, which double precision holds
%   exactly, so the only rounding is the final rounding to the port grid.

mdlName = 'coating_dryer_recipe';
if bdIsLoaded(mdlName)
    close_system(mdlName, 0);
end
new_system(mdlName);
set_param(mdlName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '2', 'StartTime', '0', 'StopTime', '10');

fcnPath = [mdlName '/recipe_fcn'];
inCoat = [mdlName '/coat'];
inHum = [mdlName '/humidity'];
outAir = [mdlName '/air'];
outHeat = [mdlName '/heat'];

add_block('simulink/User-Defined Functions/MATLAB Function', fcnPath, 'Position', [220 60 420 180]);
add_block('simulink/Sources/In1', inCoat, 'Position', [60 80 90 94]);
add_block('simulink/Sources/In1', inHum, 'Position', [60 130 90 144]);
add_block('simulink/Sinks/Out1', outAir, 'Position', [480 90 510 104]);
add_block('simulink/Sinks/Out1', outHeat, 'Position', [480 140 510 154]);

set_param(inCoat, 'Port', '1', 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(0,12,6)', 'SampleTime', '2', 'SignalType', 'real');
set_param(inHum, 'Port', '2', 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(0,12,6)', 'SampleTime', '2', 'SignalType', 'real');
set_param(outAir, 'Port', '1', 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(0,8,5)', 'SampleTime', '2', 'SignalType', 'real');
set_param(outHeat, 'Port', '2', 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(1,9,6)', 'SampleTime', '2', 'SignalType', 'real');

lines = {
    'function [air, heat] = recipe(coat, humidity)';
    'c = double(coat);';
    'h = double(humidity);';
    'lo = min(c, 1);';
    'hi = max(c - 1, 0);';
    'a0 = 1 + 2*lo + 0.5*hi;';
    'a1 = 2 + 2*hi;';
    'b0 = -3 + 4*lo - 0.5*hi;';
    'b1 = 1 - 2*lo + 1.5*hi;';
    'A = (1 - h)*a0 + h*a1;';
    'B = (1 - h)*b0 + h*b1;';
    'air = fi(floor(A*32 + 0.5)/32, 0, 8, 5);';
    'heat = fi(floor(B*64 + 0.5)/64, 1, 9, 6);';
    'end'};
code = strjoin(lines, newline);

rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnPath);
ch.Script = code;

d = ch.find('-isa', 'Stateflow.Data');
for k = 1:numel(d)
    d(k).Props.Array.Size = '1';
    switch d(k).Name
        case {'coat', 'humidity'}
            d(k).DataType = 'fixdt(0,12,6)';
        case 'air'
            d(k).DataType = 'fixdt(0,8,5)';
        case 'heat'
            d(k).DataType = 'fixdt(1,9,6)';
    end
end

% The chart's ports exist once the model has been updated; then wire the root ports.
set_param(mdlName, 'SimulationCommand', 'update');
add_line(mdlName, 'coat/1', 'recipe_fcn/1');
add_line(mdlName, 'humidity/1', 'recipe_fcn/2');
add_line(mdlName, 'recipe_fcn/1', 'air/1');
add_line(mdlName, 'recipe_fcn/2', 'heat/1');
end
