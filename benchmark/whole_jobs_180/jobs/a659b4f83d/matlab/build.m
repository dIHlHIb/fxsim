function mdlName = build()
% Two-lane motion pickup delay store.
% Lane 1 retained width a = 8 bits, lane 2 retained width b = 10 bits.
%   Retained w-bit reading: fixdt(1,w,w-5), floor rounding (toward -Inf).
%   Delay fields: p (8b), q (8b), r (10b) -> 2a+b = 26 bits.
%   Detail lane 1 = (x-2p+q)/4 ; lane 2 = (y-r)/2  (exact on 2^-8 mm grid).
%   Memory = [p; q; r] in fixdt(1,11,6); Bits = [8; 10] in fixdt(0,5,0).

Ts  = 0.0078125;
a   = 8;
b   = 10;
mdlName = 'rail_delay_store';

if bdIsLoaded(mdlName)
    close_system(mdlName, 0);
end
new_system(mdlName);
load_system(mdlName);

set_param(mdlName, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'StopTime', '10', ...
    'SaveOutput', 'off', 'SaveState', 'off', 'SignalLogging', 'off', ...
    'ReturnWorkspaceOutputs', 'off');

B = @(name) [mdlName '/' name];
SB = 'simulink/Sources/In1';
OB = 'simulink/Sinks/Out1';
DM = 'simulink/Commonly Used Blocks/Demux';
MX = 'simulink/Commonly Used Blocks/Mux';
DT = 'simulink/Signal Attributes/Data Type Conversion';
UD = 'simulink/Discrete/Unit Delay';
AD = 'simulink/Math Operations/Add';
GN = 'simulink/Math Operations/Gain';
CS = 'simulink/Sources/Constant';

tA = sprintf('fixdt(1,%d,%d)', a, a-5);   % retained lane 1 field spec
tB = sprintf('fixdt(1,%d,%d)', b, b-5);   % retained lane 2 field spec
tIn  = 'fixdt(1,11,6)';
tDet = 'fixdt(1,13,8)';
tMem = 'fixdt(1,11,6)';

% ---- Root inport -------------------------------------------------------
add_block(SB, B('Travel'), 'Position', [30 100 60 114]);
set_param(B('Travel'), 'PortDimensions', '[2]', 'OutDataTypeStr', tIn, ...
    'SampleTime', num2str(Ts));
add_block(DM, B('Split'), 'Position', [100 90 105 130]);
set_param(B('Split'), 'Outputs', '2');
add_line(mdlName, 'Travel/1', 'Split/1');

% ---- Lane 1: floor-round x to a bits, delay p and q --------------------
add_block(DT, B('RoundX'), 'Position', [160 40 230 70]);
set_param(B('RoundX'), 'OutDataTypeStr', tA, 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
add_line(mdlName, 'Split/1', 'RoundX/1');

add_block(UD, B('P_Delay'), 'Position', [280 40 320 70]);
set_param(B('P_Delay'), 'InitialCondition', '0', ...
    'SampleTime', num2str(Ts));
add_line(mdlName, 'RoundX/1', 'P_Delay/1');

add_block(UD, B('Q_Delay'), 'Position', [280 110 320 140]);
set_param(B('Q_Delay'), 'InitialCondition', '0', ...
    'SampleTime', num2str(Ts));
add_line(mdlName, 'P_Delay/1', 'Q_Delay/1');

% (x - 2p + q), exact in fixdt(1,14,6)
add_block(AD, B('Lane1Sum'), 'Position', [380 40 410 110]);
set_param(B('Lane1Sum'), 'Inputs', '+--+', 'IconShape', 'round', ...
    'OutDataTypeStr', 'fixdt(1,14,6)', 'AccumDataTypeStr', 'fixdt(1,14,6)');
add_line(mdlName, 'Split/1', 'Lane1Sum/1');
add_line(mdlName, 'P_Delay/1', 'Lane1Sum/2');
add_line(mdlName, 'P_Delay/1', 'Lane1Sum/3');
add_line(mdlName, 'Q_Delay/1', 'Lane1Sum/4');

add_block(GN, B('Lane1Scale'), 'Position', [440 50 480 80]);
set_param(B('Lane1Scale'), 'Gain', '0.25', 'OutDataTypeStr', tDet);
add_line(mdlName, 'Lane1Sum/1', 'Lane1Scale/1');

% ---- Lane 2: floor-round y to b bits, delay r ---------------------------
add_block(DT, B('RoundY'), 'Position', [160 180 230 210]);
set_param(B('RoundY'), 'OutDataTypeStr', tB, 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
add_line(mdlName, 'Split/2', 'RoundY/1');

add_block(UD, B('R_Delay'), 'Position', [280 180 320 210]);
set_param(B('R_Delay'), 'InitialCondition', '0', ...
    'SampleTime', num2str(Ts));
add_line(mdlName, 'RoundY/1', 'R_Delay/1');

% (y - r), exact in fixdt(1,14,6)
add_block(AD, B('Lane2Sum'), 'Position', [380 180 410 220]);
set_param(B('Lane2Sum'), 'Inputs', '+-', 'IconShape', 'round', ...
    'OutDataTypeStr', 'fixdt(1,14,6)', 'AccumDataTypeStr', 'fixdt(1,14,6)');
add_line(mdlName, 'Split/2', 'Lane2Sum/1');
add_line(mdlName, 'R_Delay/1', 'Lane2Sum/2');

add_block(GN, B('Lane2Scale'), 'Position', [440 190 480 220]);
set_param(B('Lane2Scale'), 'Gain', '0.5', 'OutDataTypeStr', tDet);
add_line(mdlName, 'Lane2Sum/1', 'Lane2Scale/1');

% ---- Detail output ------------------------------------------------------
add_block(MX, B('DetailMux'), 'Position', [520 60 525 200]);
set_param(B('DetailMux'), 'Inputs', '2');
add_line(mdlName, 'Lane1Scale/1', 'DetailMux/1');
add_line(mdlName, 'Lane2Scale/1', 'DetailMux/2');

add_block(OB, B('Detail'), 'Position', [580 110 620 124]);
set_param(B('Detail'), 'Port', '1', 'OutDataTypeStr', tDet);
add_line(mdlName, 'DetailMux/1', 'Detail/1');

% ---- Memory output: [p; q; r] widened exactly to fixdt(1,11,6) ----------
add_block(DT, B('P_Out'), 'Position', [340 300 400 330]);
set_param(B('P_Out'), 'OutDataTypeStr', tMem, 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_line(mdlName, 'P_Delay/1', 'P_Out/1');
add_block(DT, B('Q_Out'), 'Position', [340 340 400 370]);
set_param(B('Q_Out'), 'OutDataTypeStr', tMem, 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_line(mdlName, 'Q_Delay/1', 'Q_Out/1');
add_block(DT, B('R_Out'), 'Position', [340 380 400 410]);
set_param(B('R_Out'), 'OutDataTypeStr', tMem, 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'off');
add_line(mdlName, 'R_Delay/1', 'R_Out/1');

add_block(MX, B('MemoryMux'), 'Position', [440 300 445 410]);
set_param(B('MemoryMux'), 'Inputs', '3');
add_line(mdlName, 'P_Out/1', 'MemoryMux/1');
add_line(mdlName, 'Q_Out/1', 'MemoryMux/2');
add_line(mdlName, 'R_Out/1', 'MemoryMux/3');

add_block(OB, B('Memory'), 'Position', [580 340 620 354]);
set_param(B('Memory'), 'Port', '2', 'OutDataTypeStr', tMem);
add_line(mdlName, 'MemoryMux/1', 'Memory/1');

% ---- Bits output: constant [a; b] ---------------------------------------
add_block(CS, B('BitsConst'), 'Position', [440 470 480 500]);
set_param(B('BitsConst'), 'Value', sprintf('[%d; %d]', a, b), ...
    'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', num2str(Ts));
add_block(OB, B('Bits'), 'Position', [580 475 620 489]);
set_param(B('Bits'), 'Port', '3', 'OutDataTypeStr', 'fixdt(0,5,0)');
add_line(mdlName, 'BitsConst/1', 'Bits/1');

end
